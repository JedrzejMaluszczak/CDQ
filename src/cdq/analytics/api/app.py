import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse

import cdq.infra.airflow as backend
from cdq.analytics.api.models import (
    CreateReportingJobRequest,
    CreateReportingJobResponse,
    ListReportingJobsResponse,
    ReportingJobDetails,
    ReportingJobSummary,
)
from cdq.common.logging_setup import setup_logging

setup_logging()
app = FastAPI()
log = logging.getLogger(__name__)

log.info("API starting up")


@app.post(
    "/reportingJobs",
    status_code=status.HTTP_201_CREATED,
    response_model=CreateReportingJobResponse,
)
def create_reporting_job(request: CreateReportingJobRequest):
    job_id = backend.run_job(request.model_dump(mode="json"))
    return CreateReportingJobResponse(job_id=job_id)


@app.get(
    "/reportingJobs",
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
    "/reportingJob/{job_id}",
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
    context_list = (raw_details.get("context") or {}).get("content") or []

    job_details = ReportingJobDetails(
        job_id=raw_job.get("id", job_id),
        status=raw_details.get("status", "UNKNOWN"),
        context=context_list,
    )
    return job_details


# TODO only ZIP?
@app.get(
    "/reportingJob/{job_id}/download",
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
)
def download_report(job_id: str):
    # TODO refactor method
    status_code, details = backend.fetch_reporting_job(job_id)
    if status_code != 200:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=details)

    job_data = details["job"]["details"]

    if job_data["status"] != "FINISHED":
        raise HTTPException(
            status_code=400,
            detail=f"Job {job_id} not finished. Status: {job_data['status']}",
        )

    workdir = Path(job_data["context"]["workdir"])

    import tempfile
    import zipfile

    temp_zip = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)

    with zipfile.ZipFile(temp_zip.name, "w") as zipf:
        for file_path in workdir.glob("*"):
            if file_path.is_file():
                arcname = Path(f"report_{job_id}") / file_path.relative_to(workdir)
                zip_path = f"report_{job_id}/{file_path.name}"
                zipf.write(file_path, arcname.as_posix())

    return FileResponse(
        path=temp_zip.name,
        filename=f"report_{job_id}.zip",
        media_type="application/zip",
    )
