import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.fs as fs

from cdq.configuration.properties import ReportingFilesystemType, S3Bucket, S3Endpoint, S3SecretKey, S3AccessKey


@dataclass
class ResultContext:
    basedir: os.PathLike
    filesystem_type: str = "local"  # "local" or "s3"
    _fs: fs.FileSystem = field(init=False)
    _prefix: str = field(init=False)
    _dir: Path = field(init=False)

    def to_dict(self):
        if self.filesystem_type == "s3":
            # For S3, workdir is an S3 URI
            return {"workdir": self._dir, "content": self.inspect()}
        return {"workdir": self.workdir.as_posix(), "content": self.inspect()}

    def __post_init__(self):
        self.filesystem_type = ReportingFilesystemType()

        if self.filesystem_type == "s3":
            # Use S3FileSystem
            self._fs = self._create_s3_filesystem()
            self._s3_bucket = S3Bucket()
            self._dir = f"s3://{self._s3_bucket}/{self.basedir}/"
            self._fs.create_dir(self._dir)
        else:
            # Use LocalFileSystem (default)
            self._prefix = tempfile.mkdtemp()
            self._fs = fs.LocalFileSystem()
            self._dir = Path(f"{self._prefix}/{self.basedir}/")
            self._fs.create_dir(self._dir.as_posix())

    def _create_s3_filesystem(self) -> fs.S3FileSystem:
        """Create PyArrow S3FileSystem from configuration."""
        from pyarrow.fs import S3FileSystem


        endpoint = S3Endpoint()
        access_key = S3AccessKey()
        secret_key = S3SecretKey()

        return S3FileSystem(
            endpoint_override=endpoint if endpoint else None,
            access_key=access_key,
            secret_key=secret_key,
            region="us-east-1",  # Default
        )
    @property
    def filesystem(self) -> fs.FileSystem:
        return self._fs

    @property
    def workdir(self) -> Path:
        return self._dir

    def teardown(self):
        import shutil

        shutil.rmtree(self.workdir, ignore_errors=False)

    def inspect(self):
        # NOTE: why not wrapping these with cdq.dto.FileInfo?
        file_infos = self.filesystem.get_file_info(
            fs.FileSelector(self.workdir.as_posix(), recursive=True)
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


# NOTE: what about other file systems (e.g. S3)?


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
