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