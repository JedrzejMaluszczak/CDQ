import logging
import os
from collections import defaultdict
from functools import wraps

import pandas as pd

from cdq.dto import FileInfo, Schema

logger = logging.getLogger(__name__)


class ReportMeta(type):
    def __new__(cls, name, bases, attrs):
        # Initialize a defaultdict to store hooks and their ordered methods
        attrs["_hook_registry"] = defaultdict(list)

        # Collect decorated methods from the class
        for name, method in attrs.items():
            if callable(method) and hasattr(method, "_hook_name"):
                # Register the method under its hook name
                attrs["_hook_registry"][method._hook_name].append(method)

        return super().__new__(cls, name, bases, attrs)


def execute(hook_name):
    """
    Decorator to mark methods for a specific hook and register them.
    """

    def decorator(method):
        @wraps(method)
        def wrapper(*args, **kwargs):
            return method(*args, **kwargs)

        # Mark the method with the hook name
        wrapper._hook_name = hook_name
        return wrapper

    return decorator


class Report(metaclass=ReportMeta):
    def __init__(self, data: pd.DataFrame, schema: Schema):
        self.schema = schema
        self.data = data
        self._processed = False

    def _ensure_processed(self):
        if not self._processed:
            self.process()
            self._processed = True

    def to_excel(self, filepath: os.PathLike):
        self._ensure_processed()
        self.data.to_excel(filepath, index=False)
        return FileInfo(filepath)

    def to_csv(self, filepath: os.PathLike):
        self._ensure_processed()
        self.data.to_csv(filepath, index=False)
        return FileInfo(filepath)

    def execute_hooks(self, hook_name):
        """
        Execute all methods registered for the given hook in order.
        """
        for method in self._hook_registry.get(hook_name, []):
            method(self)

    def process(self):
        """
        Run all processing hooks in the desired order.
        """
        self.execute_hooks("before_transform")
        self.execute_hooks("on_transform")
        self.execute_hooks("after_transform")


class BusinessPartnerReport(Report):

    @execute("before_transform")
    def validate_country_codes(self):
        invalid = self.data[~self.data["country"].isin(["PL", "DE", "CH"])]
        if len(invalid) > 0:
            logger.warning(f"Invalid country codes found: {invalid}")

    @execute("on_transform")
    def validate_vat_compliance(self):
        """Validate that VAT number prefix matches country code."""

        def check_vat_compliance(row):
            country = row["country"]
            vat = row["vat_number"]

            if pd.isna(vat) or vat == "":
                return "MISSING"

            # Extract first 2 characters from VAT (country code)
            vat_prefix = vat[:2]

            if vat_prefix == country:
                return "VALID"
            else:
                return f"MISMATCH ({vat_prefix} vs {country})"

        self.data["vat_compliance"] = self.data.apply(check_vat_compliance, axis=1)

    @execute("after_transform")
    def sort_by_country(self):
        self.data = self.data.sort_values("country")


class BusinessPartnersCountByCountryReport(Report):

    @execute("before_transform")
    def validate_country_data(self):
        """Validate that country column exists and is not null."""
        if "country" not in self.data.columns:
            raise ValueError("Country column missing")

        null_countries = self.data[self.data["country"].isnull()]
        if len(null_countries) > 0:
            logger.warning(f"Found {len(null_countries)} records with null country")

    @execute("on_transform")
    def add_country_full_name(self):
        """Add human-readable country names."""
        country_map = {"PL": "Poland", "DE": "Germany", "CH": "Switzerland"}
        self.data["country_name"] = self.data["country"].map(country_map)

    @execute("on_transform")
    def calculate_percentage(self):
        """Add percentage distribution column."""
        total = self.data["count"].sum()
        self.data["percentage"] = (self.data["count"] / total * 100).round(2)

    @execute("after_transform")
    def sort_results(self):
        """Sort by count descending."""
        self.data = self.data.sort_values("count", ascending=False)
