from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
import os
from pathlib import Path

import cdq.infra.airflow as backend

app = FastAPI()


# NOTE: What, no pydantic?

import cdq.analytics.reporting as reporting


@app.post("/reportingJob/{reportId}/create")
def create_report(params: dict):

    x = {"report_id": 'business_partner_report',
         "title": 'Business Partner Report',
         "storage_id": 'storage_one',
         "format": 'xlsx'}
    return backend.run_job(x)



@app.get("/reportingJob/{id}")
def get_reporting_job_status(job_id: str):
    status, details = backend.fetch_reporting_job(job_id)
    return details


@app.get("/reportingJobs")
def list_reporting_jobs():
    status, details = backend.list_jobs()
    return {k:v['status'] for k,v in details["jobs"].items()}


@app.get("/reportingJob/{job_id}/download")
def download_report(job_id: str):
    #TODO refactor method
    status_code, details = backend.fetch_reporting_job(job_id)
    if status_code != 200:
        raise HTTPException(status_code=status_code, detail=details)

    job_data = details["job"]["details"]

    if job_data["status"] != "FINISHED":
        raise HTTPException(
            status_code=400,
            detail=f"Job {job_id} not finished. Status: {job_data['status']}"
        )

    workdir = Path(job_data["context"]["workdir"])

    import tempfile
    import zipfile

    temp_zip = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)

    with zipfile.ZipFile(temp_zip.name, 'w') as zipf:
        for file_path in workdir.glob('*'):
            if file_path.is_file():
                arcname = Path(f"report_{job_id}") / file_path.relative_to(workdir)
                zip_path = f"report_{job_id}/{file_path.name}"
                zipf.write(file_path, arcname.as_posix())

    return FileResponse(
        path=temp_zip.name,
        filename=f"report_{job_id}.zip",
        media_type="application/zip"
    )
