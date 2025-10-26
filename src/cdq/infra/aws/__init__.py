from .s3 import S3ClientFactory, S3BucketManager, S3FileUploader
from cdq.configuration.properties import (
    S3Endpoint,
    S3AccessKey,
    S3SecretKey,
    S3UseSSL,
    S3Bucket,
)


class S3Settings:
    endpoint = S3Endpoint()
    access_key = S3AccessKey()
    secret_key = S3SecretKey()
    use_ssl = S3UseSSL()
    bucket = S3Bucket()


def get_s3_client():
    return S3ClientFactory.create_client(
        endpoint_url=S3Settings.endpoint,
        access_key=S3Settings.access_key,
        secret_key=S3Settings.secret_key,
        use_ssl=S3Settings.use_ssl,
    )


def get_s3_bucket():
    return S3Settings.bucket
