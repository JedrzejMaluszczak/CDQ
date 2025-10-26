from pathlib import Path

from botocore.config import Config
import boto3
from botocore.exceptions import ClientError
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

    @staticmethod
    def test_connection(s3_client):
        """Test S3 connection by listing buckets."""
        try:
            s3_client.list_buckets()
            logger.info("Successfully connected to S3")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to S3: {e}")
            raise


class S3BucketManager:
    """Manage S3 buckets (create, check existence)."""

    @staticmethod
    def ensure_bucket_exists(s3_client, bucket_name: str):
        """Ensure bucket exists, create if it doesn't."""
        try:
            s3_client.head_bucket(Bucket=bucket_name)
            logger.info(f"Bucket '{bucket_name}' exists")
            return True
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            if error_code == "404":
                logger.info(f"Creating bucket '{bucket_name}'")
                s3_client.create_bucket(Bucket=bucket_name)
                logger.info(f"Successfully created bucket '{bucket_name}'")
                return True
            else:
                logger.error(f"Error checking bucket: {e}")
                raise


class S3FileUploader:
    """Handle file uploads to S3."""

    @staticmethod
    def upload_file(
        s3_client,
        file_path: Path,
        bucket_name: str,
        s3_key: str,
        content_type: str = "application/octet-stream",
    ):
        """Upload single file to S3."""
        s3_client.upload_file(
            str(file_path), bucket_name, s3_key, ExtraArgs={"ContentType": content_type}
        )

    @staticmethod
    def upload_files(
        s3_client, files: list[Path], bucket_name: str, prefix: str = ""
    ) -> list[str]:
        """Upload multiple files to S3."""
        uploaded_keys = []

        for file_path in files:
            s3_key = f"{prefix}/{file_path.name}" if prefix else file_path.name

            content_type = S3FileUploader._determine_content_type(file_path.suffix)

            S3FileUploader.upload_file(
                s3_client, file_path, bucket_name, s3_key, content_type
            )
            uploaded_keys.append(s3_key)
            logger.info(f"Uploaded {file_path.name} to s3://{bucket_name}/{s3_key}")

        return uploaded_keys

    @staticmethod
    def _determine_content_type(suffix: str) -> str:
        """Determine content type from file extension."""
        content_types = {
            ".xlsx": (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            ".csv": "text/csv",
            ".zip": "application/zip",
        }
        return content_types.get(suffix, "application/octet-stream")
