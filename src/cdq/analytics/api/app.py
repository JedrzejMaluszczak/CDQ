import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse
from starlette.responses import JSONResponse

import cdq.infra.airflow as backend
from cdq.analytics.api.logging_setup import setup_logging
from cdq.analytics.api.models import (
    CreateReportingJobRequest,
    CreateReportingJobResponse,
    ListReportingJobsResponse,
    ReportingJobDetails,
    ReportingJobSummary,
)
from cdq.analytics.reporting.settings import Settings

setup_logging()
app = FastAPI()
logger = logging.getLogger(__name__)

logger.info("API starting up")


@app.exception_handler(Exception)
def catch_all_exceptions(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    logger.error("Unhandled error", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.post(
    "/reporting-jobs",
    status_code=status.HTTP_201_CREATED,
    response_model=CreateReportingJobResponse,
)
def create_reporting_job(request: CreateReportingJobRequest):
    job_id = backend.run_job(request.model_dump(mode="json"))
    return CreateReportingJobResponse(job_id=job_id)


@app.get(
    "/reporting-jobs",
    response_model=ListReportingJobsResponse,
)
def list_reporting_jobs():
    status, details = backend.list_jobs()
    jobs_dict: dict[str, Any] = details.get("jobs", {})

    jobs = [
        ReportingJobSummary(job_id=job_id, status=job_data.get("status", "UNKNOWN"))
        for job_id, job_data in jobs_dict.items()
    ]

    return ListReportingJobsResponse(jobs=jobs, total=len(jobs))


@app.get(
    "/reporting-jobs/{job_id}",
    response_model=ReportingJobDetails,
)
def get_reporting_job_details(job_id: str):
    status_code, details = backend.fetch_reporting_job(job_id)
    if status_code != 200 or not details:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )

    raw_job = details.get("job", {})
    raw_details = raw_job.get("details", {})
    context_list = [
        str(x) for x in (raw_details.get("context") or {}).get("content") or []
    ]

    job_details = ReportingJobDetails(
        job_id=raw_job.get("id", job_id),
        status=raw_details.get("status", "UNKNOWN"),
        context=context_list,
    )
    return job_details


@app.get(
    "/reporting-jobs/{job_id}/download",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/zip": {"schema": {"type": "string", "format": "binary"}}
            },
            "description": "ZIP archive with report files",
        },
        400: {"description": "Job not finished / bad request"},
        404: {"description": "Job not found"},
    },
    description="NOTE! Works only for 'local' filesystem",
)
def download_report(job_id: str):
    status_code, details = backend.fetch_reporting_job(job_id)
    if status_code != 200:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=details)

    if Settings.filesystem != "local":
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Only local filesystem is supported",
        )
    job_data = details["job"]["details"]

    if job_data["status"] != "FINISHED":
        raise HTTPException(
            status_code=400,
            detail=f"Job {job_id} not finished. Status: {job_data['status']}",
        )

    return FileResponse(
        path=Path(job_data["context"]["content"][0]),
        filename=f"report_{job_id}.zip",
        media_type="application/zip",
    )
