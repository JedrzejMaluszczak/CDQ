from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from cdq.data_processing.main import (
    BusinessPartners,
    BusinessPartnersByCountry,
    MongoDataSource,
    MongoParquetTransfer,
)


class TestMongoDataSource:
    """Tests for MongoDataSource class."""

    def test_init_with_valid_parameters(self, mock_schema):
        """Test initialization with valid parameters."""

        source = MongoDataSource(
            database="test_db", storage="test_storage", schema=mock_schema
        )

        assert source.database == "test_db"
        assert source.storage == "test_storage"
        assert source.schema == mock_schema
        assert source.match == {}
        assert source.projection == mock_schema.project()

    def test_init_with_invalid_database(self, mock_schema):
        """Test initialization with invalid database raises ValueError."""

        with pytest.raises(ValueError, match="database must be a non-empty string"):
            MongoDataSource(None, "test_storage", mock_schema)

        with pytest.raises(ValueError, match="database must be a non-empty string"):
            MongoDataSource("", "test_storage", mock_schema)

    def test_init_with_invalid_storage(self, mock_schema):
        """Test initialization with invalid storage raises ValueError."""

        with pytest.raises(ValueError, match="storage must be a non-empty string"):
            MongoDataSource("test_db", None, mock_schema)

        with pytest.raises(ValueError, match="storage must be a non-empty string"):
            MongoDataSource("test_db", "", mock_schema)

    def test_init_with_invalid_schema(self):
        """Test initialization with invalid schema raises ValueError."""
        with pytest.raises(ValueError, match="schema must be a Schema instance"):
            MongoDataSource("test_db", "test_storage", None)

        with pytest.raises(ValueError, match="schema must be a Schema instance"):
            MongoDataSource("test_db", "test_storage", "not_a_schema")

    @patch("cdq.data_processing.main.mongoclient")
    def test_read_basic(self, mock_mongoclient, mock_schema):
        """Test reading data in batches."""
        mock_client = Mock()
        mock_db = Mock()
        mock_collection = Mock()
        mock_cursor = Mock()

        mock_mongoclient.return_value.__enter__ = Mock(return_value=mock_client)
        mock_mongoclient.return_value.__exit__ = Mock(return_value=False)
        mock_client.get_database.return_value = mock_db
        mock_db.get_collection.return_value = mock_collection
        mock_collection.aggregate.return_value = mock_cursor

        test_data = [
            {"_id": "1", "name": "Test 1", "country": "PL"},
            {"_id": "2", "name": "Test 2", "country": "DE"},
        ]
        mock_cursor.__iter__ = Mock(return_value=iter(test_data))

        source = MongoDataSource("test_db", "test_storage", mock_schema)

        batches = list(source.read(batch_size=1))

        assert len(batches) == 2
        assert batches[0] == [test_data[0]]
        assert batches[1] == [test_data[1]]

    def test_read_invalid_batch_size(self, mock_schema):
        """Test read with invalid batch_size raises ValueError."""

        source = MongoDataSource("test_db", "test_storage", mock_schema)

        with pytest.raises(ValueError, match="batch_size must be a positive integer"):
            next(source.read(batch_size=0))

        with pytest.raises(ValueError, match="batch_size must be a positive integer"):
            next(source.read(batch_size=-1))

    @patch("cdq.data_processing.main.mongoclient")
    def test_read_with_match_filter(self, mock_mongoclient, mock_schema):
        """Test reading with match filter."""
        # Setup mocks
        mock_client = Mock()
        mock_db = Mock()
        mock_collection = Mock()
        mock_cursor = Mock()

        mock_mongoclient.return_value.__enter__ = Mock(return_value=mock_client)
        mock_mongoclient.return_value.__exit__ = Mock(return_value=False)
        mock_client.get_database.return_value = mock_db
        mock_db.get_collection.return_value = mock_collection
        mock_collection.aggregate.return_value = mock_cursor
        mock_cursor.__iter__ = Mock(return_value=iter([]))

        source = MongoDataSource("test_db", "test_storage", mock_schema)
        source.match = {"country": "PL"}

        list(source.read(batch_size=1))

        mock_collection.aggregate.assert_called_once()
        args, kwargs = mock_collection.aggregate.call_args
        pipeline = args[0]

        assert {"$match": {"country": "PL"}} in pipeline

    @patch("cdq.data_processing.main.mongoclient")
    def test_read_with_aggregation_pipeline(self, mock_mongoclient, mock_schema):
        """Test reading with custom aggregation pipeline."""
        mock_client = Mock()
        mock_db = Mock()
        mock_collection = Mock()
        mock_cursor = Mock()

        mock_mongoclient.return_value.__enter__ = Mock(return_value=mock_client)
        mock_mongoclient.return_value.__exit__ = Mock(return_value=False)
        mock_client.get_database.return_value = mock_db
        mock_db.get_collection.return_value = mock_collection
        mock_collection.aggregate.return_value = mock_cursor
        mock_cursor.__iter__ = Mock(return_value=iter([]))

        source = MongoDataSource("test_db", "test_storage", mock_schema)
        source.aggregation_pipeline = [{"$group": {"_id": "$country"}}]

        list(source.read(batch_size=1))

        mock_collection.aggregate.assert_called_once()
        args, kwargs = mock_collection.aggregate.call_args
        pipeline = args[0]

        assert {"$group": {"_id": "$country"}} in pipeline


class TestBusinessPartners:

    def test_init_uses_correct_database(self, mock_schema):
        bp = BusinessPartners(storage="test_storage", schema=mock_schema)

        assert bp.database == "BUSINESS_PARTNER_STORAGE"
        assert bp.storage == "test_storage"
        assert bp.schema == mock_schema


class TestBusinessPartnersByCountry:
    """Tests for BusinessPartnersByCountry class."""

    def test_init_uses_correct_database_and_pipeline(self, mock_schema):
        bp = BusinessPartnersByCountry(storage="test_storage", schema=mock_schema)

        assert bp.database == "BUSINESS_PARTNER_STORAGE"
        assert bp.storage == "test_storage"
        assert bp.schema == mock_schema
        assert bp.aggregation_pipeline is not None
        assert len(bp.aggregation_pipeline) == 2
        assert {
            "$group": {"_id": "$address.country", "count": {"$sum": 1}}
        } in bp.aggregation_pipeline


class TestMongoParquetTransfer:
    """Tests for MongoParquetTransfer class."""

    def test_to_dataset_local_filesystem(
        self, mock_source, mock_schema, mock_context_local
    ):
        """Test to_dataset for local filesystem."""
        transfer = MongoParquetTransfer(mock_source, mock_schema, mock_context_local)

        result = transfer.to_dataset(batch_size=100, name="test_dataset")

        assert result is not None
        # Verify directory was created
        expected_dir = mock_context_local.workdir / "test_dataset"
        assert expected_dir.exists()
        # Verify parquet file was created
        expected_file = expected_dir / "data.parquet"
        assert expected_file.exists()

    def test_to_dataset_with_invalid_batch_size(
        self, mock_source, mock_schema, mock_context_local
    ):
        """Test to_dataset with invalid batch_size raises ValueError."""
        transfer = MongoParquetTransfer(mock_source, mock_schema, mock_context_local)

        with pytest.raises(ValueError, match="batch_size must be a positive integer"):
            transfer.to_dataset(batch_size=0, name="test")

        with pytest.raises(ValueError, match="batch_size must be a positive integer"):
            transfer.to_dataset(batch_size=-1, name="test")

    def test_to_dataset_with_invalid_name(
        self, mock_source, mock_schema, mock_context_local
    ):
        """Test to_dataset with invalid name raises ValueError."""
        transfer = MongoParquetTransfer(mock_source, mock_schema, mock_context_local)

        with pytest.raises(ValueError, match="name must be a non-empty string"):
            transfer.to_dataset(batch_size=100, name=None)

        with pytest.raises(ValueError, match="name must be a non-empty string"):
            transfer.to_dataset(batch_size=100, name="")

    def test_context_manager(self, mock_source, mock_schema, mock_context_local):
        """Test MongoParquetTransfer as context manager."""
        with MongoParquetTransfer(
            mock_source, mock_schema, mock_context_local
        ) as transfer:
            assert transfer is not None
            assert transfer.source == mock_source
            assert transfer.schema == mock_schema

    def test_context_manager_logs_error_on_exception(
        self, mock_source, mock_schema, mock_context_local
    ):
        """Test context manager logs error when exception occurs."""
        with patch("cdq.data_processing.main.logger") as mock_logger:
            try:
                with MongoParquetTransfer(mock_source, mock_schema, mock_context_local):
                    raise ValueError("Test error")
            except ValueError:
                pass

            mock_logger.error.assert_called_once()

    def test_to_dataset_unknown_filesystem(self, mock_source, mock_schema):
        """Test to_dataset with unknown filesystem raises ValueError."""
        ctx = Mock()
        ctx.filesystem_type = "unknown"
        ctx.workdir = Path("/tmp")

        transfer = MongoParquetTransfer(mock_source, mock_schema, ctx)

        with pytest.raises(ValueError, match="Unknown filesystem: unknown"):
            transfer.to_dataset(batch_size=100, name="test")
