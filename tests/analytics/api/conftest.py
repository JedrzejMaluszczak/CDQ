import pytest
from fastapi.testclient import TestClient


from cdq.analytics.api.app import app


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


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
                    "mtime": "2024-01-15T10:30:00Z",
                }
            ],
        },
    }
