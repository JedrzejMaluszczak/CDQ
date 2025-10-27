import logging
from abc import ABC, abstractmethod

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from cdq.dto import Schema
from cdq.infra.mongodb import mongoclient

logger = logging.getLogger(__name__)


class DataSource(ABC):
    @abstractmethod
    def read(self, batch_size: int):
        pass


class MongoDataSource(DataSource):
    aggregation_pipeline = None

    def __init__(self, database, storage, schema):
        # Validate parameters
        if not database or not isinstance(database, str):
            raise ValueError("database must be a non-empty string")
        if not storage or not isinstance(storage, str):
            raise ValueError("storage must be a non-empty string")
        if not schema or not isinstance(schema, Schema):
            raise ValueError("schema must be a Schema instance")

        self.database = database
        self.storage = storage
        self.schema = schema
        self.match = {}
        self.projection = self.schema.project()

    def read(self, batch_size: int):
        """
        Read data from MongoDB in batches to avoid loading everything into memory.
        """

        if not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")

        with mongoclient() as mongo:
            db = mongo.get_database(self.database)
            collection = db.get_collection(self.storage)

            pipeline = []

            if self.match:
                pipeline.insert(0, {"$match": self.match})

            # Use class attribute if defined, otherwise projection
            if self.aggregation_pipeline:
                pipeline.extend(self.aggregation_pipeline)
            elif self.projection:
                pipeline.append({"$project": self.projection})

            cursor = collection.aggregate(pipeline, batchSize=batch_size)

            batch = []
            for document in cursor:
                batch.append(document)
                if len(batch) >= batch_size:
                    yield batch
                    batch = []

            # Yield remaining documents if any
            if batch:
                yield batch
                batch = None


class BusinessPartners(MongoDataSource):
    def __init__(self, storage, schema):
        super().__init__(
            database="BUSINESS_PARTNER_STORAGE",
            storage=storage,
            schema=schema,
        )


class BusinessPartnersByCountry(MongoDataSource):
    aggregation_pipeline = [
        {"$group": {"_id": "$address.country", "count": {"$sum": 1}}},
        {"$project": {"country": "$_id", "count": 1}},
    ]

    def __init__(self, storage, schema):
        super().__init__(
            database="BUSINESS_PARTNER_STORAGE",
            storage=storage,
            schema=schema,
        )


class DataTransfer(ABC):
    def __init__(self, source: DataSource, schema: Schema, context):
        if not isinstance(source, DataSource):
            raise ValueError("source must be a DataSource instance")
        if not schema or not isinstance(schema, Schema):
            raise ValueError("schema must be a Schema instance")
        if not hasattr(context, "workdir"):
            raise ValueError("context must have 'workdir' attribute")

        self.source = source
        self.schema = schema
        self.context = context

    @abstractmethod
    def to_dataset(self, batch_size: int, name: str):
        raise NotImplementedError


class MongoParquetTransfer(DataTransfer):
    def __init__(self, source: DataSource, schema: Schema, context):
        super().__init__(source, schema, context)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            logger.error(f"MongoParquetTransfer error: {exc_val}")
        return False

    def to_dataset(self, batch_size: int, name: str):
        if not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        if not name or not isinstance(name, str):
            raise ValueError("name must be a non-empty string")

        schema_ = self.schema.as_arrow()
        if self.context.filesystem_type == "s3":
            filesystem = self.context.filesystem
            basedir_path = f"{self.context._pyarrow_path}{name}/"
            output_file_path = f"{basedir_path}data.parquet"

            filesystem.create_dir(basedir_path)

            with pq.ParquetWriter(
                output_file_path, filesystem=filesystem, schema=schema_
            ) as writer:
                for batch in self.source.read(batch_size):
                    record_batch = pa.RecordBatch.from_pylist(batch, schema=schema_)
                    writer.write_batch(record_batch)

            return ds.dataset(basedir_path, filesystem=filesystem)

        elif self.context.filesystem_type == "local":
            basedir = self.context.workdir / name
            basedir.mkdir(parents=True, exist_ok=True)
            output_file = basedir / "data.parquet"

            with pq.ParquetWriter(output_file.as_posix(), schema=schema_) as writer:
                for batch in self.source.read(batch_size):
                    record_batch = pa.RecordBatch.from_pylist(batch, schema=schema_)
                    writer.write_batch(record_batch)

            return ds.dataset(basedir.as_posix())
        else:
            raise ValueError(f"Unknown filesystem: {self.context.filesystem_type}")
