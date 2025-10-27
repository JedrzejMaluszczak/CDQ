import logging
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.fs as fs

from cdq.analytics.reporting.settings import Settings
from cdq.infra.aws import S3Settings

logger = logging.getLogger(__name__)


@dataclass
class ResultContext:
    basedir: os.PathLike
    filesystem_type: str = "local"  # "local" or "s3"
    _fs: fs.FileSystem = field(init=False)
    _prefix: str = field(init=False)
    _dir: Path | str = field(init=False)
    _final_files_paths: list[str] | list[Path] | None = field(init=False)

    def to_dict(self):
        if self.filesystem_type == "s3":
            # For S3, workdir is an S3 URI
            return {"workdir": self._dir, "content": self.inspect()}
        return {"workdir": self.workdir.as_posix(), "content": self.inspect()}

    def __post_init__(self):
        self.filesystem_type = Settings.filesystem
        self._final_files_paths = None

        if self.filesystem_type == "s3":
            # Use S3FileSystem
            self._fs = fs.S3FileSystem(
                endpoint_override=S3Settings.endpoint,
                access_key=S3Settings.access_key,
                secret_key=S3Settings.secret_key,
                region="us-east-1",
            )
            self._s3_bucket = S3Settings.bucket
            self._s3_key = f"{self.basedir}/"
            self._dir = f"s3://{self._s3_bucket}/{self._s3_key}"
            self._pyarrow_path = f"{self._s3_bucket}/{self._s3_key}"
            self._fs.create_dir(self._pyarrow_path)
        elif self.filesystem_type == "local":
            # Use LocalFileSystem
            self._prefix = tempfile.mkdtemp()
            self._fs = fs.LocalFileSystem()
            self._dir = Path(f"{self._prefix}/{self.basedir}/")
            self._fs.create_dir(self._dir.as_posix())
        else:
            raise ValueError(f"Unsupported filesystem: {self.filesystem_type}")

    @property
    def filesystem(self) -> fs.FileSystem:
        return self._fs

    @property
    def workdir(self) -> Path:
        if self.filesystem_type == "s3":
            return Path(self._dir)
        return self._dir

    def teardown(self, files_path):
        """
        Delete temporary files.
        Save output file paths to _final_files_paths
        """

        if self.filesystem_type == "s3":
            try:
                from cdq.infra.aws import get_s3_client

                s3_client = get_s3_client()

                paginator = s3_client.get_paginator("list_objects_v2")
                pages = paginator.paginate(Bucket=self._s3_bucket, Prefix=self._s3_key)

                all_keys = []
                for page in pages:
                    if "Contents" in page:
                        for obj in page["Contents"]:
                            all_keys.append({"Key": obj["Key"]})

                if all_keys:
                    s3_client.delete_objects(
                        Bucket=self._s3_bucket, Delete={"Objects": all_keys}
                    )
                    logger.info(
                        f"Deleted folder: s3://{self._s3_bucket}/{self._s3_key} ({len(all_keys)} objects)"
                    )
                else:
                    logger.debug(f"Folder empty: s3://{self._s3_bucket}/{self._s3_key}")

            except Exception:
                logger.error("Error during s3 temp file cleanup.", exc_info=True)

        else:
            # Since the final zip file and temporary files are in the same folder,
            # we delete them without deleting the zip file.
            # It is worth considering saving the final file elsewhere.
            import shutil

            for p in self.workdir.iterdir():
                if p.is_file():
                    if str(p) != files_path[0]:
                        p.unlink(missing_ok=True)
                elif p.is_dir():
                    shutil.rmtree(p, ignore_errors=False)

        self._final_files_paths = files_path

    def inspect(self):
        if self._final_files_paths:
            return self._final_files_paths

        if self.filesystem_type == "s3":
            selector_path = self._pyarrow_path
        else:
            selector_path = self.workdir.as_posix()

        file_infos = self.filesystem.get_file_info(
            fs.FileSelector(selector_path, recursive=True)
        )

        ## Convert PyArrow FileInfo objects to dictionaries
        result = []
        for file_info in file_infos:
            result.append(
                {
                    "path": file_info.path,
                    "type": (
                        file_info.type.name.lower() if file_info.type else "unknown"
                    ),
                    "size": file_info.size if file_info.size is not None else 0,
                    "mtime": file_info.mtime.isoformat() if file_info.mtime else None,
                }
            )

        return result


@dataclass
class HandledResponse:
    status: str
    context: ResultContext

    def to_dict(self):
        return {"status": self.status, "context": self.context.to_dict()}

    def set_running(self):
        self.status = "RUNNING"

    def set_finished(self):
        self.status = "FINISHED"

    def set_error(self):
        self.status = "ERROR"
