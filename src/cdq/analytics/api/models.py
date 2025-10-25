from enum import Enum
from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field, field_validator


class ReportFormat(str, Enum):
    XLSX = "xlsx"
    CSV = "csv"


class JobStatus(str, Enum):
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"
    ERROR = "ERROR"
    UNKNOWN = "UNKNOWN"


class ReportId(str, Enum):
    BUSINESS_PARTNER_REPORT = "business_partner_report"
    BUSINESS_PARTNERS_COUNT_BY_COUNTRY = "business_partners_count_by_country"


class CreateReportingJobRequest(BaseModel):
    report_id: ReportId = Field(
        description="One of supported report identifiers",
    )
    title: str = Field(min_length=1, max_length=200, description="Title of the report")
    format: ReportFormat = Field(default=ReportFormat.XLSX, description="Output format")
    storage_id: str = Field(
        min_length=1,
        description="ID of the storage to use",
        default="storage_one",
    )
    filesystem: Literal["local", "s3"] = "local"

    model_config = {
        "str_strip_whitespace": True,
        "json_schema_extra": {
            "examples": [
                {
                    "report_id": "business_partner_report",
                    "title": "Business Partner Report",
                    "format": "xlsx",
                    "storage_id": "storage_one",
                },
            ]
        },
    }

    @field_validator("report_id", mode="before")
    @classmethod
    def normalize_report_id(cls, v):
        if isinstance(v, str):
            return v.strip().lower()
        return v


class CreateReportingJobResponse(BaseModel):
    job_id: str = Field(description="Job ID")


class ReportingJobSummary(BaseModel):
    job_id: str = Field(description="Job ID")
    status: JobStatus = Field(description="Job status")
    model_config = {"use_enum_values": True}


class ListReportingJobsResponse(BaseModel):
    jobs: List[ReportingJobSummary] = Field(default_factory=list)
    total: int = Field(ge=0)


class ReportingJobDetails(ReportingJobSummary):
    context: List[Dict[str, Any]] = Field(default_factory=list)  # TODO it may change
