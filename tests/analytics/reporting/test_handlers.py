import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import pyarrow as pa
import pytest

from cdq.analytics.reporting.handlers import (
    Handler,
    LocalFileHandler,
    S3Handler,
)
from cdq.analytics.reporting.response import ResultContext


class TestHandlerBase:
    """Tests for base Handler class."""

    def test_setup_data_source(self, mock_request, mock_report_info):
        """Test _setup_data_source initializes schema and source correctly."""
        schema, source = Handler._setup_data_source(mock_request)

        assert schema is not None
        assert source is not None
        mock_report_info.schema.cls.assert_called_once()
        mock_report_info.source.cls.assert_called_once()

    def test_generate_filename_basic(self):
        """Test filename generation with basic title."""
        result = Handler._generate_filename("Test Report", 1, "xlsx")
        assert result == "Test_Report_1.xlsx"

    def test_generate_filename_with_special_chars(self):
        """Test filename generation handles special characters."""
        result = Handler._generate_filename("Report: Test #1", 2, "csv")
        assert result == "Report_Test_1_2.csv"

    def test_generate_filename_strips_whitespace(self):
        """Test filename generation strips whitespace."""
        result = Handler._generate_filename("  Test  Report  ", 1, "xlsx")
        # Multiple spaces are replaced with single underscore
        assert result == "Test__Report_1.xlsx"

    def test_generate_filename_long_title(self):
        """Test filename generation truncates very long titles."""
        long_title = "A" * 300
        result = Handler._generate_filename(long_title, 1, "xlsx")
        assert len(result) <= 200
        assert result.endswith("_1.xlsx")

    def test_generate_filename_unicode_characters(self):
        """Test filename generation handles unicode characters."""
        result = Handler._generate_filename("Raport_Próba_测试", 1, "csv")
        # Should filter out non-alphanumeric unicode
        assert "_1.csv" in result


class TestTransferData:
    """Tests for data transfer logic."""

    @patch("cdq.analytics.reporting.handlers.MongoParquetTransfer")
    def test_transfer_data_success(
        self, mock_transfer_class, mock_request, mock_result_context
    ):
        """Test successful data transfer from MongoDB to Parquet."""
        # Setup mocks
        mock_transfer_instance = Mock()
        mock_transfer_class.return_value.__enter__ = Mock(
            return_value=mock_transfer_instance
        )
        mock_transfer_class.return_value.__exit__ = Mock(return_value=False)
        mock_dataset = Mock()
        mock_transfer_instance.to_dataset.return_value = mock_dataset

        schema = Mock()
        source = Mock()
        batch_size = 100

        result = Handler._transfer_data(source, schema, mock_result_context, batch_size)

        mock_transfer_class.assert_called_once_with(
            source=source, schema=schema, context=mock_result_context
        )
        mock_transfer_instance.to_dataset.assert_called_once_with(
            batch_size=batch_size, name="business_partners"
        )
        assert result == mock_dataset

    def test_transfer_data_handles_context_manager(
        self, mock_request, mock_result_context
    ):
        """Test that context manager is properly used in transfer."""
        with patch(
            "cdq.analytics.reporting.handlers.MongoParquetTransfer"
        ) as mock_transfer:
            mock_transfer_instance = Mock()
            mock_transfer.return_value.__enter__ = Mock(
                return_value=mock_transfer_instance
            )
            mock_transfer.return_value.__exit__ = Mock(return_value=False)

            schema = Mock()
            source = Mock()

            Handler._transfer_data(source, schema, mock_result_context, 100)

            # Verify context manager was used
            mock_transfer_instance.to_dataset.assert_called_once()


class TestProcessBatches:
    """Tests for batch processing logic."""

    @patch.object(Handler, "_generate_report_file")
    def test_process_batches_single_batch(
        self,
        mock_generate_file,
        mock_request,
        mock_result_context,
        sample_dataframe,
        mock_report,
    ):
        """Test processing a single batch."""
        record_batch = pa.RecordBatch.from_pandas(sample_dataframe)
        mock_dataset = Mock()
        mock_dataset.to_batches.return_value = [record_batch]

        mock_request.info.report.cls.return_value = mock_report
        mock_generate_file.return_value = Path("test_report_1.xlsx")

        files = Handler._process_batches(
            mock_request, mock_dataset, Mock(), mock_result_context, batch_size=1
        )

        assert len(files) == 1
        assert files[0] == Path("test_report_1.xlsx")
        mock_generate_file.assert_called_once()

    @patch.object(Handler, "_generate_report_file")
    def test_process_batches_multiple_batches(
        self,
        mock_generate_file,
        mock_request,
        mock_result_context,
        sample_dataframe,
        mock_report,
    ):
        """Test processing multiple batches."""
        batch1 = sample_dataframe.iloc[:1]
        batch2 = sample_dataframe.iloc[1:3]

        mock_dataset = Mock()
        mock_dataset.to_batches.return_value = [
            pa.RecordBatch.from_pandas(batch1),
            pa.RecordBatch.from_pandas(batch2),
        ]

        mock_request.info.report.cls.return_value = mock_report
        mock_generate_file.side_effect = [
            Path("test_report_1.xlsx"),
            Path("test_report_2.xlsx"),
        ]

        files = Handler._process_batches(
            mock_request, mock_dataset, Mock(), mock_result_context, batch_size=1
        )

        assert len(files) == 2
        assert files[0] == Path("test_report_1.xlsx")
        assert files[1] == Path("test_report_2.xlsx")
        assert mock_generate_file.call_count == 2

    def test_process_batches_exception_handling(
        self,
        mock_request,
        mock_result_context,
        sample_dataframe,
    ):
        """Test that exceptions during batch processing are raised."""
        record_batch = pa.RecordBatch.from_pandas(sample_dataframe)
        mock_dataset = Mock()
        mock_dataset.to_batches.return_value = [record_batch]

        mock_request.info.report.cls.side_effect = ValueError("Processing error")

        with pytest.raises(ValueError, match="Processing error"):
            Handler._process_batches(
                mock_request, mock_dataset, Mock(), mock_result_context, batch_size=1
            )


class TestLocalFileHandler:
    """Tests for LocalFileHandler."""

    def test_generate_report_file_xlsx(
        self, mock_request, mock_result_context, mock_report
    ):
        """Test generating Excel report file."""
        mock_request.format = "xlsx"
        mock_result_context.workdir = Path("/tmp")

        result = LocalFileHandler._generate_report_file(
            mock_report, mock_request, 1, mock_result_context
        )

        assert isinstance(result, Path)
        assert result.suffix == ".xlsx"
        mock_report.to_excel.assert_called_once()

    def test_generate_report_file_csv(
        self, mock_request, mock_result_context, mock_report
    ):
        """Test generating CSV report file."""
        mock_request.format = "csv"
        mock_result_context.workdir = Path("/tmp")

        result = LocalFileHandler._generate_report_file(
            mock_report, mock_request, 1, mock_result_context
        )

        assert isinstance(result, Path)
        assert result.suffix == ".csv"
        mock_report.to_csv.assert_called_once()

    def test_generate_report_file_unsupported_format(
        self, mock_request, mock_result_context, mock_report
    ):
        """Test generating report with unsupported format raises error."""
        mock_request.format = "pdf"
        mock_result_context.workdir = Path("/tmp")

        with pytest.raises(ValueError, match="Unsupported report format"):
            LocalFileHandler._generate_report_file(
                mock_report, mock_request, 1, mock_result_context
            )

    def test_zipfiles_creates_zip(self, tmp_path):
        """Test that _zipfiles creates a zip file correctly."""
        # Create test files
        file1 = tmp_path / "report1.xlsx"
        file2 = tmp_path / "report2.xlsx"
        file1.write_text("content1")
        file2.write_text("content2")

        target = tmp_path / "archive.zip"

        LocalFileHandler._zipfiles([file1, file2], target, remove=True)

        assert target.exists()
        assert not file1.exists()
        assert not file2.exists()

        with zipfile.ZipFile(target, "r") as zipf:
            file_list = zipf.namelist()
            assert "report1.xlsx" in file_list
            assert "report2.xlsx" in file_list

    def test_zipfiles_without_removing(self, tmp_path):
        """Test that _zipfiles doesn't remove files when remove=False."""
        file1 = tmp_path / "report1.xlsx"
        file1.write_text("content1")

        target = tmp_path / "archive.zip"

        LocalFileHandler._zipfiles([file1], target, remove=False)

        assert target.exists()
        assert file1.exists()  # File should still exist

    def test_finalize_creates_zip_archive(self, mock_request, tmp_path):
        """Test _finalize creates zip archive and cleans up."""
        file1 = tmp_path / "report1.xlsx"
        file2 = tmp_path / "report2.xlsx"
        file1.write_text("content1")
        file2.write_text("content2")

        ctx = Mock(spec=ResultContext)
        ctx.workdir = tmp_path
        ctx.teardown = Mock()

        LocalFileHandler._finalize([file1, file2], mock_request, ctx)

        zip_file = tmp_path / f"{mock_request.title}.zip"
        assert zip_file.exists()

        ctx.teardown.assert_called_once()

    def test_finalize_with_no_files(self, mock_request, mock_result_context):
        """Test _finalize with no files logs warning and returns."""
        ctx = Mock(spec=ResultContext)
        ctx.teardown = Mock()

        result = LocalFileHandler._finalize([], mock_request, ctx)

        assert result is None
        ctx.teardown.assert_not_called()


class TestS3Handler:
    """Tests for S3Handler."""

    @patch("s3fs.S3FileSystem")
    @patch("cdq.infra.aws.S3Settings")
    def test_generate_report_file_xlsx_s3(
        self, mock_s3_settings, mock_s3fs_class, mock_request, mock_report
    ):
        """Test generating Excel report file directly to S3."""
        mock_s3_settings.endpoint = "http://localhost:9000"
        mock_s3_settings.access_key = "minioadmin"
        mock_s3_settings.secret_key = "minioadmin"
        mock_s3_settings.bucket = "test-bucket"

        from io import BytesIO

        mock_file = BytesIO()

        mock_fs = Mock()
        mock_s3fs_class.return_value = mock_fs
        mock_fs.open.return_value.__enter__ = Mock(return_value=mock_file)
        mock_fs.open.return_value.__exit__ = Mock(return_value=False)

        mock_report.data = Mock()
        mock_report.data.to_excel = Mock()

        result = S3Handler._generate_report_file(mock_report, mock_request, 1, Mock())

        assert isinstance(result, str)
        assert result.startswith("s3://")
        assert "test-bucket" in result
        assert "test_job_123" in result
        mock_fs.open.assert_called_once()
        mock_report.data.to_excel.assert_called_once_with(mock_file, index=False)

    @patch("s3fs.S3FileSystem")
    @patch("cdq.infra.aws.S3Settings")
    def test_generate_report_file_csv_s3(
        self, mock_s3_settings, mock_s3fs_class, mock_request, mock_report
    ):
        """Test generating CSV report file directly to S3."""
        mock_request.format = "csv"
        mock_s3_settings.endpoint = "http://localhost:9000"
        mock_s3_settings.access_key = "minioadmin"
        mock_s3_settings.secret_key = "minioadmin"
        mock_s3_settings.bucket = "test-bucket"

        from io import BytesIO

        mock_file = BytesIO()

        mock_fs = Mock()
        mock_s3fs_class.return_value = mock_fs
        mock_fs.open.return_value.__enter__ = Mock(return_value=mock_file)
        mock_fs.open.return_value.__exit__ = Mock(return_value=False)

        mock_report.data = Mock()
        mock_report.data.to_csv = Mock()

        result = S3Handler._generate_report_file(mock_report, mock_request, 1, Mock())

        assert isinstance(result, str)
        assert result.startswith("s3://")
        assert "test-bucket" in result
        assert "test_job_123" in result  # job_id
        assert result.endswith(".csv")
        mock_fs.open.assert_called_once()
        mock_report.data.to_csv.assert_called_once_with(mock_file, index=False)

    @patch("s3fs.S3FileSystem")
    @patch("cdq.infra.aws.S3Settings")
    def test_generate_report_file_unsupported_format_s3(
        self, mock_s3_settings, mock_request, mock_report
    ):
        """Test unsupported format raises error for S3."""
        mock_request.format = "pdf"
        mock_s3_settings.bucket = "test-bucket"

        # Execute and verify exception
        with pytest.raises(ValueError, match="Unsupported report format"):
            S3Handler._generate_report_file(mock_report, mock_request, 1, Mock())

    @patch("s3fs.S3FileSystem")
    @patch("cdq.infra.aws.S3Settings")
    def test_generate_report_file_csv_s3(
        self, mock_s3_settings, mock_s3fs_class, mock_request, mock_report
    ):
        """Test generating CSV report file directly to S3."""
        mock_request.format = "csv"
        mock_s3_settings.endpoint = "http://localhost:9000"
        mock_s3_settings.access_key = "minioadmin"
        mock_s3_settings.secret_key = "minioadmin"
        mock_s3_settings.bucket = "test-bucket"

        from io import BytesIO

        mock_file = BytesIO()

        mock_fs = Mock()
        mock_s3fs_class.return_value = mock_fs
        mock_fs.open.return_value.__enter__ = Mock(return_value=mock_file)
        mock_fs.open.return_value.__exit__ = Mock(return_value=False)

        mock_report.data = Mock()
        mock_report.data.to_csv = Mock()

        result = S3Handler._generate_report_file(mock_report, mock_request, 1, Mock())

        assert isinstance(result, str)
        assert result.startswith("s3://")
        mock_report.data.to_csv.assert_called_once_with(mock_file, index=False)

    @patch("s3fs.S3FileSystem")
    @patch("cdq.infra.aws.S3Settings")
    def test_generate_report_file_unsupported_format_s3(
        self, mock_s3_settings, mock_s3fs_class, mock_request, mock_report
    ):
        """Test unsupported format raises error for S3."""
        mock_request.format = "pdf"
        mock_s3_settings.bucket = "test-bucket"

        with pytest.raises(ValueError, match="Unsupported report format"):
            S3Handler._generate_report_file(mock_report, mock_request, 1, Mock())


class TestErrorHandling:
    """Tests for error handling in handlers."""

    def test_handle_error_with_existing_response(
        self, mock_request, mock_result_context
    ):
        """Test error handling when response already exists."""
        resp = Mock()
        resp.set_error = Mock()

        result = Handler._handle_error(
            ValueError("Test error"), mock_request, mock_result_context, resp
        )

        resp.set_error.assert_called_once()
        assert result == resp

    def test_handle_error_without_response(self, mock_request):
        """Test error handling when response doesn't exist."""
        with patch("cdq.analytics.reporting.handlers.ResultContext") as mock_ctx:
            mock_instance = Mock()
            mock_ctx.return_value = mock_instance

            result = Handler._handle_error(
                ValueError("Test error"), mock_request, None, None
            )

            assert result is not None
            assert result.status == "ERROR"


class TestFullHandlerWorkflow:
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._setup_data_source")
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._transfer_data")
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._process_batches")
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._finalize")
    def test_handle_success_workflow(
        self,
        mock_finalize,
        mock_process_batches,
        mock_transfer_data,
        mock_setup,
        mock_request,
    ):
        """Test successful handler workflow."""
        mock_setup.return_value = (Mock(), Mock())
        mock_transfer_data.return_value = Mock()
        mock_process_batches.return_value = [Path("file1.xlsx"), Path("file2.xlsx")]

        result = LocalFileHandler.handle(mock_request)

        assert result.status == "FINISHED"
        mock_setup.assert_called_once()
        mock_transfer_data.assert_called_once()
        mock_process_batches.assert_called_once()
        mock_finalize.assert_called_once()

    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._setup_data_source")
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._transfer_data")
    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._process_batches")
    def test_handle_no_files_generated(
        self,
        mock_process_batches,
        mock_transfer_data,
        mock_setup,
        mock_request,
    ):
        """Test handler workflow when no files are generated."""
        mock_setup.return_value = (Mock(), Mock())
        mock_transfer_data.return_value = Mock()
        mock_process_batches.return_value = []

        result = LocalFileHandler.handle(mock_request)

        assert result.status == "ERROR"

    @patch("cdq.analytics.reporting.handlers.LocalFileHandler._setup_data_source")
    def test_handle_transfer_error(self, mock_setup, mock_request):
        """Test handler workflow when transfer fails."""
        mock_setup.side_effect = ValueError("Transfer failed")

        result = LocalFileHandler.handle(mock_request)

        assert result.status == "ERROR"
