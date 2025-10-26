from dataclasses import dataclass
from typing import Optional, Literal
from uuid import uuid4

from cdq.analytics.resources import ResourceInfo, ResourceLookup


@dataclass
class ReportRequest:
    info: ResourceInfo
    title: str
    format: Literal["xlsx", "csv"]
    storage_id: str
    job_id: Optional[str] = None
    filesystem: Literal["local", "s3"] = "local"
    s3_bucket: Optional[str] = None

    def __post_init__(self):

        if not self.title or not self.title.strip():
            raise ValueError("title cannot be empty or whitespace only")

        if len(self.title) > 200:
            raise ValueError("title must be 200 characters or less")

        if not self.storage_id or not self.storage_id.strip():
            raise ValueError("storage_id cannot be empty")

        valid_formats = ["xlsx", "csv"]
        if self.format not in valid_formats:
            raise ValueError(
                f"format must be one of {valid_formats}, got '{self.format}'"
            )

        # Normalize title (strip whitespace)
        self.title = self.title.strip()

    @property
    def context_path(self):
        if not self.job_id:
            self.job_id = uuid4().hex
        return f"{self.storage_id}/{self.job_id}"


def request(
        report_id: str,
        storage_id: str,
        title: str = "Report",
        format: Literal["xlsx", "csv"] = "xlsx",
        filesystem: Literal["local", "s3"] = "local",
        s3_bucket: Optional[str] = None,
        job_id: Optional[str] = None,
):
    if not report_id:
        raise ValueError("no `report_id` provided")
    info = ResourceLookup.getinfo(report_id)

    return ReportRequest(
        info=info,
        title=title,
        format=format,
        storage_id=storage_id,
        filesystem=filesystem,
        s3_bucket=s3_bucket,
        job_id=job_id,
    )
