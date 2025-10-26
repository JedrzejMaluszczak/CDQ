import abc
from typing import Any, Optional, Type

from .base import get_config

config = get_config()


class Property(abc.ABC):
    key: str

    def __init__(
        self,
        raises: bool = True,
        astype: Optional[Type] = None,
        default: Optional[Any] = None,
    ):
        self.default = default
        self.astype = astype
        self.raises = raises

    def __get__(self, instance, owner=None):
        return config.get(
            section_option=self.key,
            default=self.default,
            raises=self.raises,
            astype=self.astype,
        )


class MongoUrl(Property):
    key = "mongo.url"


class S3Bucket(Property):
    key = "s3.bucket"


class S3Endpoint(Property):
    key = "s3.endpoint"


class S3AccessKey(Property):
    key = "s3.access_key"


class S3SecretKey(Property):
    key = "s3.secret_key"


class S3UseSSL(Property):
    key = "s3.use_ssl"
    astype = bool

class ReportingFilesystemType(Property):
    key = "reporting.filesystem"
    default = "local"  # "local" or "s3"

class ReportingBatchSize(Property):
    key = "reporting.batch_size"

    def __init__(self):
        super().__init__(astype=int, default=100)