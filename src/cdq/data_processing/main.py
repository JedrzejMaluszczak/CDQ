from abc import ABC, abstractmethod
from typing import Any

import pyarrow as pa
import pyarrow.dataset as ds

from cdq.dto import Schema
from cdq.infra.mongodb import mongoclient


class DataSource(ABC):
    @abstractmethod
    def read(self):
        pass


class MongoDataSource(DataSource):
    aggregation_pipeline = None

    def __init__(self, database, storage, schema):
        self.database = database
        self.storage = storage
        self.schema = schema
        self.match = {}
        self.projection = self.schema.project()

    def read(self):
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

            return collection.aggregate(pipeline)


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
        # FIXME: there goes the memory
        data = pa.RecordBatch.from_pylist(list(self.source.read()), schema=schema_)
        basedir = self.context.workdir / name
        basedir.mkdir(parents=True, exist_ok=True)
        ds.write_dataset(
            data, base_dir=basedir.as_posix(), schema=schema_, format="parquet"
        )
        return ds.dataset(basedir.as_posix())
