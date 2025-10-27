import abc
from typing import Any, Optional, Type

from .base import get_config

config = get_config()

_MISSING = object()


class Property(abc.ABC):
    key: str
    default: Any = None
    astype: Optional[Type] = None
    raises: bool = True

    def __init__(
        self,
        *,
        raises: Any = _MISSING,
        astype: Any = _MISSING,
        default: Any = _MISSING,
    ):
        if raises is not _MISSING:
            self.raises = raises
        if astype is not _MISSING:
            self.astype = astype
        if default is not _MISSING:
            self.default = default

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
    astype = int
    default = 100
