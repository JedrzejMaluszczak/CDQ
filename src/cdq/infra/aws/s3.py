from botocore.config import Config
import boto3
import logging

logger = logging.getLogger(__name__)


class S3ClientFactory:
    """Factory for creating S3 clients (MinIO compatible)."""

    @staticmethod
    def create_client(
        endpoint_url: str = None,
        access_key: str = None,
        secret_key: str = None,
        use_ssl: bool = False,
    ):
        """Create S3 client"""
        if endpoint_url:
            logger.info(f"Connecting to MinIO at {endpoint_url}")
            config = Config(signature_version="s3v4", s3={"addressing_style": "path"})
            return boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                config=config,
                use_ssl=use_ssl,
            )
        else:
            logger.info("Using AWS S3")
            return boto3.client("s3")


