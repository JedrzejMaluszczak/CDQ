from abc import ABC, abstractmethod
from typing import Any

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from cdq.dto import Schema
from cdq.infra.mongodb import mongoclient


class DataSource(ABC):
    @abstractmethod
    def read(self, batch_size: int):
        pass


class MongoDataSource(DataSource):
    aggregation_pipeline = None

    def __init__(self, database, storage, schema):
        self.database = database
        self.storage = storage
        self.schema = schema
        self.match = {}
        self.projection = self.schema.project()


    def read(self, batch_size: int):
        """
        Read data from MongoDB in batches to avoid loading everything into memory.
        """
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


# NOTE: would like to use context type annotation
# but there's potential problem with that currently
class DataTransfer:
    def __init__(self, source: DataSource, schema: Schema, context):
        self.source = source
        self.schema = schema
        self.context = context

    def to_dataset(self, batch_size: int, name: str):
        raise NotImplementedError


class MongoParquetTransfer(DataTransfer):
    # TODO: as filesystem access is required at some stage,
    # maybe it would be a good idea to use the transfer object like this
    """
    with MongoParquetTransfer(source=source, schema=schema, context=context) as transfer:
        ds = transfer.to_dataset(batch_size=10_000, name='businesspartners')
        ...

    """

    def to_dataset(self, batch_size: int, name: str):
        schema_ = self.schema.as_arrow()
        basedir = self.context.workdir / name
        basedir.mkdir(parents=True, exist_ok=True)
        
        output_file = basedir / "data.parquet"
        
        with pq.ParquetWriter(output_file.as_posix(), schema=schema_) as writer:
            for batch in self.source.read(batch_size):
                record_batch = pa.RecordBatch.from_pylist(batch, schema=schema_)
                writer.write_batch(record_batch)
        
        return ds.dataset(basedir.as_posix())
