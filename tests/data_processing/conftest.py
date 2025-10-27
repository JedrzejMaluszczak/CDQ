import tempfile
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from cdq.data_processing.main import (
    DataSource,
)
from cdq.dto.schema import Field, Schema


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
def mock_source():

    source = Mock(spec=DataSource)
    source.read = Mock(
        return_value=[
            [{"id": "1", "name": "Test 1", "country": "PL"}],
        ]
    )
    return source


@pytest.fixture
def mock_schema():
    schema = MockSchema()
    return schema


@pytest.fixture
def mock_context_local(tmp_path):
    ctx = Mock()
    ctx.filesystem_type = "local"
    ctx.workdir = tmp_path
    return ctx
