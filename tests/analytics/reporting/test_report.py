import logging
import tempfile
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from cdq.analytics.reporting.report import (
    BusinessPartnerReport,
    BusinessPartnersCountByCountryReport,
    Report,
    ReportMeta,
    execute,
)
from cdq.dto import FileInfo, Schema


class TestExecuteDecorator:
    """Tests for the execute decorator."""

    def test_execute_decorator_marks_method(self):
        """Test that execute decorator properly marks methods."""

        @execute("test_hook")
        def test_method():
            return "test"

        assert hasattr(test_method, "_hook_name")
        assert test_method._hook_name == "test_hook"

    def test_execute_decorator_preserves_function(self):
        """Test that execute decorator preserves function functionality."""

        @execute("test_hook")
        def add_numbers(a, b):
            return a + b

        result = add_numbers(2, 3)
        assert result == 5


class TestReportMeta:
    """Tests for ReportMeta metaclass."""

    def test_metaclass_creates_hook_registry(self):
        """Test that metaclass creates hook registry."""

        class TestReport(Report, metaclass=ReportMeta):
            @execute("hook1")
            def method1(self):
                pass

            @execute("hook1")
            def method2(self):
                pass

            @execute("hook2")
            def method3(self):
                pass

        assert hasattr(TestReport, "_hook_registry")
        assert len(TestReport._hook_registry["hook1"]) == 2
        assert len(TestReport._hook_registry["hook2"]) == 1

    def test_metaclass_hooks_within_same_class(self):
        """Test that multiple hooks in same class are registered correctly."""

        class SingleReport(Report, metaclass=ReportMeta):
            @execute("before_transform")
            def method1(self):
                pass

            @execute("before_transform")
            def method2(self):
                pass

            @execute("on_transform")
            def method3(self):
                pass

        assert len(SingleReport._hook_registry["before_transform"]) == 2
        assert len(SingleReport._hook_registry["on_transform"]) == 1


class TestReportBase:
    """Tests for base Report class."""

    def test_report_initialization(self, mock_schema, sample_business_partners_data):
        """Test Report initialization."""
        report = Report(sample_business_partners_data, mock_schema)

        assert report.schema == mock_schema
        assert report.data is not None
        assert not report._processed

    def test_ensure_processed_calls_process(
        self, mock_schema, sample_business_partners_data
    ):
        """Test that _ensure_processed calls process when needed."""
        report = Report(sample_business_partners_data, mock_schema)
        report.process = Mock()

        report._ensure_processed()

        assert report._processed
        report.process.assert_called_once()

    def test_ensure_processed_only_processes_once(
        self, mock_schema, sample_business_partners_data
    ):
        """Test that _ensure_processed only processes once."""
        report = Report(sample_business_partners_data, mock_schema)
        report.process = Mock()

        report._ensure_processed()
        report._ensure_processed()

        assert report.process.call_count == 1

    def test_to_excel_creates_file(self, mock_schema, sample_business_partners_data):
        """Test that to_excel creates a file."""
        report = Report(sample_business_partners_data, mock_schema)

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "test_report.xlsx"
            result = report.to_excel(filepath)

            assert isinstance(result, FileInfo)
            assert filepath.exists()

    def test_to_csv_creates_file(self, mock_schema, sample_business_partners_data):
        """Test that to_csv creates a file."""
        report = Report(sample_business_partners_data, mock_schema)

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "test_report.csv"
            result = report.to_csv(filepath)

            assert isinstance(result, FileInfo)
            assert filepath.exists()

    def test_to_excel_calls_process(self, mock_schema, sample_business_partners_data):
        """Test that to_excel calls process."""
        report = Report(sample_business_partners_data, mock_schema)
        report.process = Mock()

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "test_report.xlsx"
            report.to_excel(filepath)

            report.process.assert_called_once()

    def test_execute_hooks_calls_registered_methods(self):
        """Test that execute_hooks calls registered methods."""

        class TestReport(Report, metaclass=ReportMeta):
            def __init__(self, data, schema):
                super().__init__(data, schema)
                self.method1_called = False
                self.method2_called = False

            @execute("test_hook")
            def method1(self):
                self.method1_called = True

            @execute("test_hook")
            def method2(self):
                self.method2_called = True

        report = TestReport(pd.DataFrame(), Mock())
        report.execute_hooks("test_hook")

        assert report.method1_called
        assert report.method2_called

    def test_execute_hooks_empty_registry(self):
        """Test that execute_hooks handles empty hook registry."""
        report = Report(pd.DataFrame(), Mock())
        # Should not raise
        report.execute_hooks("non_existent_hook")

    def test_process_executes_hooks_in_order(self):
        """Test that process executes hooks in correct order."""

        class TestReport(Report, metaclass=ReportMeta):
            def __init__(self, data, schema):
                super().__init__(data, schema)
                self.execution_order = []

            @execute("before_transform")
            def before(self):
                self.execution_order.append("before")

            @execute("on_transform")
            def on(self):
                self.execution_order.append("on")

            @execute("after_transform")
            def after(self):
                self.execution_order.append("after")

        report = TestReport(pd.DataFrame(), Mock())
        report.process()

        assert report.execution_order == ["before", "on", "after"]


class TestBusinessPartnerReport:
    """Tests for BusinessPartnerReport."""

    def test_init(self, mock_schema, sample_business_partners_data):
        """Test BusinessPartnerReport initialization."""
        report = BusinessPartnerReport(sample_business_partners_data, mock_schema)

        assert isinstance(report, BusinessPartnerReport)
        assert report.schema == mock_schema

    def test_validate_country_codes_with_valid_data(self, mock_schema):
        """Test country validation with valid data."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE", "CH"],
                "vat_number": ["PL123", "DE456", "CH789"],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        # Should not raise
        report.validate_country_codes()

    def test_validate_country_codes_with_invalid_data(self, mock_schema, caplog):
        """Test country validation with invalid data."""
        data = pd.DataFrame(
            {
                "country": ["PL", "FR", "CH"],  # FR is invalid
                "vat_number": ["PL123", "FR456", "CH789"],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        with caplog.at_level(logging.WARNING):
            report.validate_country_codes()

        assert "Invalid country codes found" in caplog.text

    def test_validate_vat_compliance_valid(self, mock_schema):
        """Test VAT compliance validation with valid data."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE"],
                "vat_number": ["PL123456", "DE789012"],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        report.validate_vat_compliance()

        assert "vat_compliance" in report.data.columns
        assert all(report.data["vat_compliance"] == "VALID")

    def test_validate_vat_compliance_mismatch(self, mock_schema):
        """Test VAT compliance validation with mismatched data."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE"],
                "vat_number": ["DE123456", "PL789012"],  # Mismatched
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        report.validate_vat_compliance()

        assert "vat_compliance" in report.data.columns
        compliance_values = report.data["vat_compliance"].values
        assert "MISMATCH" in compliance_values[0]
        assert "MISMATCH" in compliance_values[1]

    def test_validate_vat_compliance_missing(self, mock_schema):
        """Test VAT compliance validation with missing VAT numbers."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE", "CH"],
                "vat_number": ["PL123456", "", None],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        report.validate_vat_compliance()

        assert "vat_compliance" in report.data.columns
        compliance = report.data["vat_compliance"].tolist()
        assert "MISSING" in compliance

    def test_sort_by_country(self, mock_schema):
        """Test that sort_by_country sorts data correctly."""
        data = pd.DataFrame(
            {
                "country": ["CH", "PL", "DE"],
                "vat_number": ["CH123", "PL456", "DE789"],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        report.sort_by_country()

        expected_order = ["CH", "DE", "PL"]
        assert report.data["country"].tolist() == expected_order

    def test_process_executes_all_hooks(
        self, mock_schema, sample_business_partners_data
    ):
        """Test that process executes all hooks by checking the results."""
        report = BusinessPartnerReport(sample_business_partners_data, mock_schema)

        assert "vat_compliance" not in report.data.columns
        original_order = report.data["country"].tolist()

        report.process()

        # Verify all hooks executed by checking their effects:
        # 1. validate_vat_compliance should add vat_compliance column
        assert "vat_compliance" in report.data.columns

        # 2. sort_by_country should sort the data
        sorted_order = report.data["country"].tolist()
        assert sorted_order == sorted(original_order) or sorted_order == sorted(
            original_order, reverse=False
        )

    def test_full_report_workflow(self, mock_schema):
        """Test complete report workflow."""
        data = pd.DataFrame(
            {
                "business_partner_id": ["1", "2"],
                "name": ["Company A", "Company B"],
                "country": ["CH", "PL"],
                "vat_number": ["CH123", "PL456"],
            }
        )
        report = BusinessPartnerReport(data, mock_schema)

        # Process the report
        report.process()

        # Check that vat_compliance was added
        assert "vat_compliance" in report.data.columns
        assert all(report.data["vat_compliance"] == "VALID")

        # Check that data is sorted by country
        assert report.data["country"].tolist() == ["CH", "PL"]


class TestBusinessPartnersCountByCountryReport:
    """Tests for BusinessPartnersCountByCountryReport."""

    def test_init(self, mock_schema, sample_count_by_country_data):
        """Test BusinessPartnersCountByCountryReport initialization."""
        report = BusinessPartnersCountByCountryReport(
            sample_count_by_country_data, mock_schema
        )

        assert isinstance(report, BusinessPartnersCountByCountryReport)
        assert report.schema == mock_schema

    def test_validate_country_data_with_valid_data(
        self, mock_schema, sample_count_by_country_data
    ):
        """Test country data validation with valid data."""
        report = BusinessPartnersCountByCountryReport(
            sample_count_by_country_data, mock_schema
        )

        # Should not raise
        report.validate_country_data()

    def test_validate_country_data_missing_country_column(self, mock_schema):
        """Test country data validation with missing country column."""
        data = pd.DataFrame({"count": [100, 50]})
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        with pytest.raises(ValueError, match="Country column missing"):
            report.validate_country_data()

    def test_validate_country_data_with_null_countries(self, mock_schema, caplog):
        """Test country data validation with null countries."""
        data = pd.DataFrame(
            {
                "country": ["PL", None, "DE"],
                "count": [100, 50, 30],
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        with caplog.at_level(logging.WARNING):
            report.validate_country_data()

        assert "Found 1 records with null country" in caplog.text

    def test_add_country_full_name(self, mock_schema):
        """Test that country names are added correctly."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE", "CH"],
                "count": [100, 50, 30],
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        report.add_country_full_name()

        assert "country_name" in report.data.columns
        assert report.data["country_name"].tolist() == [
            "Poland",
            "Germany",
            "Switzerland",
        ]

    def test_add_country_full_name_with_invalid_country(self, mock_schema):
        """Test that invalid countries are not mapped."""
        data = pd.DataFrame(
            {
                "country": ["PL", "XX"],  # XX is not in the map
                "count": [100, 50],
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        report.add_country_full_name()

        assert "country_name" in report.data.columns
        # Check first value is correct
        assert report.data["country_name"].iloc[0] == "Poland"
        # Check second value is NaN (unmapped country)
        assert pd.isna(report.data["country_name"].iloc[1])

    def test_calculate_percentage(self, mock_schema):
        """Test percentage calculation."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE", "CH"],
                "count": [100, 50, 50],  # Total: 200
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        report.calculate_percentage()

        assert "percentage" in report.data.columns
        assert (
            report.data[report.data["country"] == "PL"]["percentage"].values[0] == 50.0
        )
        assert (
            report.data[report.data["country"] == "DE"]["percentage"].values[0] == 25.0
        )

    def test_sort_results(self, mock_schema):
        """Test that sort_results sorts by count descending."""
        data = pd.DataFrame(
            {
                "country": ["PL", "DE", "CH"],
                "count": [30, 100, 50],
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        report.sort_results()

        assert report.data["count"].tolist() == [100, 50, 30]

    def test_process_executes_all_hooks(
        self, mock_schema, sample_count_by_country_data
    ):
        """Test that process executes all hooks by checking the results."""
        report = BusinessPartnersCountByCountryReport(
            sample_count_by_country_data, mock_schema
        )

        assert "country_name" not in report.data.columns
        assert "percentage" not in report.data.columns
        original_order = report.data["count"].tolist()

        report.process()

        assert "country_name" in report.data.columns

        assert "percentage" in report.data.columns

        # 3. sort_results should sort by count descending
        sorted_counts = report.data["count"].tolist()
        assert sorted_counts == sorted(original_order, reverse=True)

    def test_full_report_workflow(self, mock_schema):
        """Test complete report workflow."""
        data = pd.DataFrame(
            {
                "country": ["DE", "PL", "CH"],
                "count": [50, 100, 30],
            }
        )
        report = BusinessPartnersCountByCountryReport(data, mock_schema)

        report.process()

        # Check that country names were added
        assert "country_name" in report.data.columns
        assert "Poland" in report.data["country_name"].values

        # Check that percentages were calculated
        assert "percentage" in report.data.columns

        # Check that data is sorted by count descending
        assert report.data["count"].tolist() == [100, 50, 30]
