import pytest
from fastapi.testclient import TestClient


from cdq.analytics.api.app import app



@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def sample_job_request():
    """Sample job request data."""
    return {
        "report_id": "business_partner_report",
        "title": "Test Report",
        "format": "xlsx",
        "storage_id": "storage_one"
    }


@pytest.fixture
def sample_job_response():
    """Sample job response data."""
    return {
        "job_id": "test_job_123",
        "status": "FINISHED",
        "context": {
            "workdir": "/tmp/test_workdir",
            "content": [
                {
                    "path": "/tmp/test_workdir/report.xlsx",
                    "type": "file",
                    "size": 1024,
                    "mtime": "2024-01-15T10:30:00Z"
                }
            ]
        }
    }



@pytest.fixture
def sample_jobs_list():
    """Sample jobs list data."""
    return {
        "job_1": {"status": "FINISHED"},
        "job_2": {"status": "RUNNING"},
        "job_3": {"status": "ERROR"}
    }
