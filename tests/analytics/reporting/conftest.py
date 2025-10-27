import tempfile
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from cdq.analytics.reporting.request import ReportRequest
from cdq.analytics.reporting.response import ResultContext
from cdq.dto import Schema


class MockSchema(Schema):

    def typemap_define(self):
        return {
            "id": str,
            "name": str,
            "country": str,
        }

    def project(self):
        return {
            "id": "$_id",
            "name": "$name",
            "country": "$country",
        }


@pytest.fixture
def mock_report_info():
    """Create a mock ResourceInfo for testing."""
    mock_info = Mock()
    mock_info.schema.cls = Mock(return_value=Mock())
    mock_info.source.cls = Mock(return_value=Mock())
    mock_info.report.cls = Mock(return_value=Mock())
    return mock_info


@pytest.fixture
def mock_request(mock_report_info):
    """Create a mock ReportRequest for testing."""
    request = Mock(spec=ReportRequest)
    request.info = mock_report_info
    request.title = "Test Report"
    request.format = "xlsx"
    request.storage_id = "storage_one"
    request.job_id = "test_job_123"
    request.context_path = "storage_one/test_job_123"
    return request


@pytest.fixture
def mock_result_context():
    """Create a mock ResultContext."""
    with tempfile.TemporaryDirectory() as tmpdir:
        ctx = Mock(spec=ResultContext)
        ctx.workdir = Path(tmpdir)
        ctx.teardown = Mock()
        yield ctx


@pytest.fixture
def sample_dataframe():
    """Create sample test data."""
    return pd.DataFrame(
        {
            "business_partner_id": ["1", "2", "3"],
            "name": ["Company A", "Company B", "Company C"],
            "country": ["PL", "DE", "CH"],
            "vat_number": ["PL123", "DE456", "CH789"],
        }
    )


@pytest.fixture
def mock_report(sample_dataframe):
    """Create a mock Report instance."""
    report = Mock()
    report.data = sample_dataframe
    report.to_excel = Mock(return_value=Mock(path="test.xlsx"))
    report.to_csv = Mock(return_value=Mock(path="test.csv"))
    return report


@pytest.fixture
def sample_business_partners_data():
    """Sample business partner data."""
    return pd.DataFrame(
        {
            "business_partner_id": ["1", "2", "3", "4", "5"],
            "name": ["Company A", "Company B", "Company C", "Company D", "Company E"],
            "country": ["PL", "DE", "CH", "PL", "FR"],
            "vat_number": ["PL123456", "DE789012", "CH345678", "DE999999", "PL111111"],
        }
    )


@pytest.fixture
def sample_count_by_country_data():
    """Sample count by country data."""
    return pd.DataFrame(
        {
            "country": ["PL", "DE", "CH"],
            "count": [100, 50, 30],
        }
    )


@pytest.fixture
def mock_schema():
    schema = MockSchema()
    return schema
