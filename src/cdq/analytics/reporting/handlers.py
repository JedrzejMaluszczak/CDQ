import logging
import os
import zipfile
from abc import ABC, abstractmethod
from pathlib import Path

from cdq.infra.aws import get_s3_client, S3BucketManager, S3FileUploader, get_s3_bucket

from cdq.data_processing import MongoParquetTransfer


from .request import ReportRequest
from .response import HandledResponse, ResultContext
from ..api.models import ReportFormat

logger = logging.getLogger(__name__)

# TODO: Handle error, ZIP files


class Handler(ABC):
    @abstractmethod
    def handle(self, request: ReportRequest) -> HandledResponse:
        """
        Process a report request.
        Args:
            request: The report request to process

        Returns:
            HandledResponse with results
        """
        pass

    @classmethod
    def _generate_filename(
        cls, title: str, index: int, format: str, max_length: int = 200
    ) -> str:
        """Generate a safe filename with index."""
        safe_title = "".join(
            c for c in title if c.isalnum() or c in (" ", "-", "_")
        ).strip()
        safe_title = safe_title.replace(" ", "_")

        if len(safe_title) > max_length - 20:
            safe_title = safe_title[: max_length - 20]

        return f"{safe_title}_{index}.{format}"

    @classmethod
    def _setup_data_source(cls, request: ReportRequest):
        """Initialize schema and data source from request."""
        schema = request.info.schema.cls()
        source = request.info.source.cls(storage=request.storage_id, schema=schema)
        return schema, source

    @classmethod
    def _transfer_data(
        cls, source, schema: any, ctx: ResultContext, batch_size: int = 10
    ):
        """Transfer data from source to dataset format."""
        transfer = MongoParquetTransfer(source=source, schema=schema, context=ctx)
        # TODO: Currently loads all data into memory
        dataset = transfer.to_dataset(batch_size=batch_size, name="business_partners")
        return dataset

    @classmethod
    def _generate_report_file(
        cls, report, request: ReportRequest, index: int, ctx: ResultContext,
    ) -> Path:
        """
        Generate a report file in the requested format.
        Returns the path to the generated file.
        """
        if request.format == ReportFormat.XLSX:
            filename = cls._generate_filename(request.title, index, "xlsx")
            filepath = ctx.workdir / filename
            report.to_excel(filepath.as_posix())
            logger.debug(f"Generated Excel report: {filename}")
            return filepath

        elif request.format == ReportFormat.CSV:
            filename = cls._generate_filename(request.title, index, "csv")
            filepath = ctx.workdir / filename
            report.to_csv(filepath.as_posix())
            logger.debug(f"Generated CSV report: {filename}")
            return filepath

        else:
            # TODO: validation?
            logger.warning(f"Unsupported format: {request.format}, defaulting to xlsx")
            filename = cls._generate_filename(request.title, index, "xlsx")
            filepath = ctx.workdir / filename
            report.to_excel(filepath.as_posix())
            return filepath

    @classmethod
    def _process_batches(
        cls,
        request: ReportRequest,
        dataset,
        schema,
        ctx: ResultContext,
        batch_size: int = 1,
    ) -> list[Path]:
        """
        Process data batches and generate report files.
        Returns a list of generated file paths.
        """
        files = []
        batch_count = 0

        for batch in dataset.to_batches(batch_size=batch_size):
            batch_count += 1
            logger.info(f"Processing batch {batch_count}")

            try:
                report = request.info.report.cls(batch.to_pandas(), schema=schema)

                # Generate report file
                filepath = cls._generate_report_file(report, request, batch_count, ctx)
                files.append(filepath)

            except Exception as e:
                logger.error(
                    f"Error processing batch {batch_count}: {e}", exc_info=True
                )
                # TODO: fail?
                # Continue with next batch instead of failing completely
                continue

        return files

    @classmethod
    @abstractmethod
    def _archive_files(
        cls,
        files: list[Path],
        request: ReportRequest,
        ctx: ResultContext,
    ) -> Path:
        """
        Archive the generated files.
        Abstract method - each handler implements its own archiving strategy.

        Args:
            files: List of file paths to archive
            request: The report request
            ctx: Result context

        Returns:
            Path to the archive file
        """
        pass

    @classmethod
    def _handle_error(
        cls,
        e: Exception,
        request: ReportRequest,
        ctx: ResultContext = None,
        resp: HandledResponse = None,
    ) -> HandledResponse:
        """Handle errors during processing."""
        logger.error(f"Error during report generation: {e}", exc_info=True)

        if resp:
            resp.set_error()
        else:
            # Create error response if resp was not initialized
            if ctx is None:
                ctx = ResultContext(basedir=request.context_path)
            resp = HandledResponse(status="ERROR", context=ctx)

        return resp


class LocalFileHandler(Handler):
    @classmethod
    def _zipfiles(cls, files, target, remove=True):
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zipf:
            for file in files:
                zipf.write(file)
        for file in files:
            os.remove(file)

    @classmethod
    def _archive_files(
        cls, files: list[Path], request: ReportRequest, ctx: ResultContext
    ) -> Path:
        """Archive files using ZIP format to local filesystem."""
        if not files:
            logger.warning("No files to archive")
            return None

        logger.info("Preparing report archive")
        zip_filename = f"{request.title}.zip"
        zippath = ctx.workdir / zip_filename

        cls._zipfiles(files, target=zippath.as_posix(), remove=True)
        logger.info(f"Report archive created: {zip_filename}")

        return zippath

    @classmethod
    def handle(cls, request):
        """
        Process a report request with local file storage.

        Workflow:
        1. Initialize schema and data source
        2. Set up context and response
        3. Transfer data from MongoDB to Parquet
        4. Process data in batches and generate reports
        5. Archive the results to ZIP
        6. Handle errors and cleanup
        """
        ctx = None
        resp = None

        try:
            # Initialize components
            schema, source = cls._setup_data_source(request)
            ctx = ResultContext(basedir=request.context_path)
            resp = HandledResponse(status="UNKNOWN", context=ctx)

            logger.info(f"Starting report generation for job: {request.job_id}")
            resp.set_running()

            # Transfer and process data
            dataset = cls._transfer_data(source, schema, ctx, batch_size=100)
            files = cls._process_batches(request, dataset, schema, ctx, batch_size=100)

            if not files:
                logger.warning("No report files were generated")
                resp.set_error()
                return resp

            cls._archive_files(files, request, ctx)

            resp.set_finished()
            logger.info("Report generation completed successfully")
            return resp

        except Exception as e:
            return cls._handle_error(e, request, ctx, resp)


class S3Handler(Handler):
    """Handler that stores reports directly to S3."""

    @classmethod
    def _archive_files(
        cls, files: list[Path], request: ReportRequest, ctx: ResultContext
    ) -> str:
        """
        Upload report files to S3 or MinIO.
        """
        s3_client = get_s3_client()
        bucket_name = request.s3_bucket or get_s3_bucket()
        S3BucketManager.ensure_bucket_exists(s3_client, bucket_name)

        uploaded_keys = S3FileUploader.upload_files(
            s3_client, files, bucket_name, prefix=request.job_id
        )

        s3_uri = f"s3://{bucket_name}/{uploaded_keys[0]}/" if uploaded_keys else None
        logger.info(f"All files uploaded to {s3_uri}")
        return s3_uri

    @classmethod
    def handle(cls, request: ReportRequest) -> HandledResponse:
        """
        Process a report request with S3 storage.

        Workflow:
        1. Initialize schema and data source
        2. Set up context and response
        3. Transfer data from MongoDB to Parquet
        4. Process data in batches and generate reports
        5. Upload files to S3
        6. Handle errors and cleanup
        """
        ctx = None
        resp = None

        try:
            # Initialize components
            schema, source = cls._setup_data_source(request)
            ctx = ResultContext(basedir=request.context_path)
            resp = HandledResponse(status="UNKNOWN", context=ctx)

            logger.info(f"Starting report generation for job: {request.job_id}")
            resp.set_running()

            # Transfer and process data
            dataset = cls._transfer_data(source, schema, ctx, batch_size=100)
            files = cls._process_batches(request, dataset, schema, ctx, batch_size=100)

            if not files:
                logger.warning("No report files were generated")
                resp.set_error()
                return resp

            # Upload to S3
            cls._archive_files(files, request, ctx)

            resp.set_finished()
            logger.info("Report generation completed successfully")
            return resp

        except Exception as e:
            return cls._handle_error(e, request, ctx, resp)
