import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import status

from cdq.analytics.api.models import JobStatus, ReportFormat, ReportId


class TestCreateReportingJob:
    """Test cases for POST /reportingJobs endpoint."""

    @pytest.mark.parametrize(
        "report_id, expected_report_id",
        [
            ("business_partner_report", ReportId.BUSINESS_PARTNER_REPORT.value),
            (" business_partner_report ", ReportId.BUSINESS_PARTNER_REPORT.value),
            ("BUSINESS_PARTNER_REPORT", ReportId.BUSINESS_PARTNER_REPORT.value),
            ("Business_Partner_Report", ReportId.BUSINESS_PARTNER_REPORT.value),
            ("Business_PARTNER_Report ", ReportId.BUSINESS_PARTNER_REPORT.value),
            (
                "business_partners_count_by_country",
                ReportId.BUSINESS_PARTNERS_COUNT_BY_COUNTRY.value,
            ),
            (
                " business_partners_count_by_country ",
                ReportId.BUSINESS_PARTNERS_COUNT_BY_COUNTRY.value,
            ),
            (
                "BUSINESS_PARTNERS_COUNT_BY_COUNTRY",
                ReportId.BUSINESS_PARTNERS_COUNT_BY_COUNTRY.value,
            ),
            (
                " BUsiness_parTNERS_count_BY_country",
                ReportId.BUSINESS_PARTNERS_COUNT_BY_COUNTRY.value,
            ),
            (
                "BUsiness_parTNERS_count_BY_COUNTRY ",
                ReportId.BUSINESS_PARTNERS_COUNT_BY_COUNTRY.value,
            ),
        ],
    )
    @patch("cdq.infra.airflow.run_job")
    def test_create_reporting_job_success(
        self,
        mock_run_job,
        client,
        report_id,
        expected_report_id,
    ):
        """Test successful job creation."""
        mock_run_job.return_value = "test_job_123"
        request_data = {
            "report_id": report_id,
            "title": "Test Report",
            "format": "xlsx",
            "storage_id": "storage_one",
        }

        response = client.post("/reportingJobs", json=request_data)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"job_id": "test_job_123"}

        request_data["report_id"] = expected_report_id
        print(request_data)
        mock_run_job.assert_called_once_with(request_data)

    @patch("cdq.infra.airflow.run_job")
    def test_create_reporting_job_with_defaults(self, mock_run_job, client):
        """Test job creation with default values."""
        mock_run_job.return_value = "test_job_456"

        minimal_request = {
            "title": "Minimal Report",
            "report_id": ReportId.BUSINESS_PARTNER_REPORT.value,
        }

        response = client.post("/reportingJobs", json=minimal_request)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"job_id": "test_job_456"}

        expected_request = {
            "report_id": "business_partner_report",
            "title": "Minimal Report",
            "format": "xlsx",
            "storage_id": "storage_one",
        }
        mock_run_job.assert_called_once_with(expected_request)

    @pytest.mark.parametrize(
        "title, format, report_id, storage_id",
        [
            (
                "",
                ReportFormat.XLSX.value,
                ReportId.BUSINESS_PARTNER_REPORT.value,
                "storage_id",
            ),
            ("Title", "Invalid", ReportId.BUSINESS_PARTNER_REPORT.value, "storage_id"),
            ("Title", "", ReportId.BUSINESS_PARTNER_REPORT.value, "storage_id"),
            (
                "Title",
                ReportFormat.XLSX.value,
                ReportId.BUSINESS_PARTNER_REPORT.value,
                "",
            ),
            ("Title", "invalid", ReportId.BUSINESS_PARTNER_REPORT.value, "storage_id"),
            ("Title", ReportFormat.XLSX.value, "", "storage_id"),
            ("Title", ReportFormat.XLSX.value, "invalid", "storage_id"),
        ],
    )
    def test_create_reporting_job_validation_error(
        self, client, title, format, report_id, storage_id
    ):
        """Test job creation with invalid data."""
        invalid_request = {
            "title": title,
            "format": format,
            "report_id": report_id,
            "storage_id": storage_id,
        }

        response = client.post("/reportingJobs", json=invalid_request)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestListReportingJobs:
    """Test cases for GET /reportingJobs endpoint."""

    @patch("cdq.infra.airflow.list_jobs")
    def test_list_reporting_jobs_non_200_status(self, mock_list_jobs, client):
        """Test jobs listing when backend returns non-200 status."""
        mock_list_jobs.return_value = (500, {"error": "Internal server error"})

        response = client.get("/reportingJobs")

        # Should still try to process the response
        # The app doesn't check the status_code from list_jobs
        assert response.status_code == status.HTTP_200_OK

    @patch("cdq.infra.airflow.list_jobs")
    def test_list_reporting_jobs_success(self, mock_list_jobs, client):
        """Test successful jobs listing."""

        mock_list_jobs.return_value = (
            200,
            {
                "jobs": {
                    "job_1": {"status": JobStatus.FINISHED.value},
                    "job_2": {"status": JobStatus.RUNNING.value},
                    "job_3": {"status": JobStatus.ERROR.value},
                }
            },
        )

        response = client.get("/reportingJobs")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert "jobs" in data
        assert "total" in data
        assert len(data["jobs"]) == 3
        assert data["total"] == 3

        job_ids = [job["job_id"] for job in data["jobs"]]
        assert "job_1" in job_ids
        assert "job_2" in job_ids
        assert "job_3" in job_ids

    @patch("cdq.infra.airflow.list_jobs")
    def test_list_reporting_jobs_empty(self, mock_list_jobs, client):
        """Test jobs listing when no jobs exist."""
        mock_list_jobs.return_value = (200, {"jobs": {}})

        response = client.get("/reportingJobs")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["jobs"] == []
        assert data["total"] == 0

    @patch("cdq.infra.airflow.list_jobs")
    def test_list_reporting_jobs_with_unknown_status(self, mock_list_jobs, client):
        """Test jobs listing with unknown status."""
        jobs_with_unknown = {
            "job_1": {"status": JobStatus.FINISHED.value},
            "job_2": {},  # missing status
            "job_3": {"status": JobStatus.UNKNOWN.value},
        }
        mock_list_jobs.return_value = (200, {"jobs": jobs_with_unknown})

        response = client.get("/reportingJobs")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # check that unknown status defaults to  JobStatus.UNKNOWN.value
        job_statuses = [job["status"] for job in data["jobs"]]
        assert JobStatus.FINISHED.value in job_statuses
        assert JobStatus.UNKNOWN.value in job_statuses


class TestGetReportingJobDetails:
    """Test cases for GET /reportingJob/{id} endpoint."""

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_get_job_details_invalid_response_structure(self, mock_fetch_job, client):
        """Test job details retrieval with malformed response."""
        mock_fetch_job.return_value = (200, {"invalid": "structure"})

        response = client.get("/reportingJob/test_job_123")

        assert response.status_code == status.HTTP_200_OK
        # Should handle missing job field gracefully
        data = response.json()
        assert data["job_id"] == "test_job_123"
        assert data["status"] == "UNKNOWN"

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_get_job_details_success(self, mock_fetch_job, client, sample_job_response):
        """Test successful job details retrieval."""
        mock_fetch_job.return_value = (
            200,
            {"job": {"id": "test_job_123", "details": sample_job_response}},
        )

        response = client.get("/reportingJob/test_job_123")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["job_id"] == "test_job_123"
        assert data["status"] == JobStatus.FINISHED.value
        assert "context" in data
        assert len(data["context"]) == 1

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_get_job_details_not_found(self, mock_fetch_job, client):
        """Test job details retrieval when job doesn't exist."""
        mock_fetch_job.return_value = (400, "Job not found")

        response = client.get("/reportingJob/nonexistent_job")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["detail"] == "Job not found"

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_get_job_details_empty_response(self, mock_fetch_job, client):
        """Test job details retrieval with empty response."""
        mock_fetch_job.return_value = (200, None)

        response = client.get("/reportingJob/test_job_123")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_get_job_details_missing_fields(self, mock_fetch_job, client):
        """Test job details retrieval with missing fields."""
        mock_fetch_job.return_value = (
            200,
            {
                "job": {
                    "id": "test_job_123",
                    "details": {
                        "status": JobStatus.RUNNING.value
                        # Missing context
                    },
                }
            },
        )

        response = client.get("/reportingJob/test_job_123")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["job_id"] == "test_job_123"
        assert data["status"] == JobStatus.RUNNING.value
        assert data["context"] == []


class TestDownloadReport:
    """Test cases for GET /reportingJob/{job_id}/download endpoint."""

    @patch("cdq.analytics.api.app.Settings")
    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_download_report_success(
        self, mock_fetch_job, mock_settings, client, sample_job_response
    ):
        """Test successful report download."""
        mock_settings.filesystem = "local"

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            test_file = temp_path / "report.zip"
            test_file.write_text("test content")

            mock_fetch_job.return_value = (
                200,
                {
                    "job": {
                        "details": {
                            "status": JobStatus.FINISHED.value,
                            "context": {"content": [str(test_file)]},
                        }
                    }
                },
            )

            response = client.get("/reportingJob/test_job_123/download")

            assert response.status_code == status.HTTP_200_OK
            assert response.headers["content-type"] == "application/zip"
            assert "attachment" in response.headers["content-disposition"]

    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_download_report_job_not_found(self, mock_fetch_job, client):
        """Test download when job doesn't exist."""
        mock_fetch_job.return_value = (400, "Job not found")

        response = client.get("/reportingJob/nonexistent_job/download")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("cdq.analytics.api.app.Settings")
    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_download_report_job_not_finished(
        self, mock_fetch_job, mock_settings, client
    ):
        """Test download when job is not finished."""
        mock_settings.filesystem = "local"

        mock_fetch_job.return_value = (
            200,
            {
                "job": {
                    "details": {
                        "status": JobStatus.RUNNING.value,
                        "context": {"content": ["/tmp/test.zip"]},
                    }
                }
            },
        )

        response = client.get("/reportingJob/test_job_123/download")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "not finished" in response.json()["detail"]

    @patch("cdq.analytics.api.app.Settings")
    @patch("cdq.infra.airflow.fetch_reporting_job")
    def test_download_report_job_error_status(
        self, mock_fetch_job, mock_settings, client
    ):
        """Test download when job has error status."""
        mock_settings.filesystem = "local"

        mock_fetch_job.return_value = (
            200,
            {
                "job": {
                    "details": {
                        "status": JobStatus.ERROR.value,
                        "context": {"content": ["/tmp/test.zip"]},
                    }
                }
            },
        )

        response = client.get("/reportingJob/test_job_123/download")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "not finished" in response.json()["detail"]
