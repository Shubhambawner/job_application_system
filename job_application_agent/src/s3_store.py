import logging
import mimetypes
import os
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Dict, Any, Optional, Union

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)

# Cloudflare R2 / S3 Configuration from dev_resources/cloudflare_s3_api.md
CLFR_ACCESS_KEY_ID = os.environ.get("CLFR_ACCESS_KEY_ID", "YOUR_CLFR_ACCESS_KEY_ID")
CLFR_SECRET_ACCESS_KEY = os.environ.get("CLFR_SECRET_ACCESS_KEY", "YOUR_CLFR_SECRET_ACCESS_KEY")
CLFR_ENDPOINTS_FOR_S3 = os.environ.get("CLFR_ENDPOINTS_FOR_S3", "https://b7ea933749718380a94e3f5d54edbfc5.r2.cloudflarestorage.com")
CLFR_PUB_BASE_URL = os.environ.get("CLFR_PUB_BASE_URL", "https://pub-8accd4b8b74246628454e2f205c3e588.r2.dev")
CLFR_BUCKET_NAME = os.environ.get("CLFR_BUCKET_NAME", "default-bucket")
CLFR_PREFIX = os.environ.get("CLFR_PREFIX", "jobsearch")


class S3Store:
    """
    Cloudflare R2 (S3-compatible) storage manager.
    Handles uploading task artifacts (screenshots, logs, transcripts, resumes)
    and downloading remote resumes or assets.
    """

    def __init__(
        self,
        endpoint_url: str = CLFR_ENDPOINTS_FOR_S3,
        access_key_id: str = CLFR_ACCESS_KEY_ID,
        secret_access_key: str = CLFR_SECRET_ACCESS_KEY,
        bucket_name: str = CLFR_BUCKET_NAME,
        prefix: str = CLFR_PREFIX
    ):
        self.endpoint_url = endpoint_url
        self.bucket_name = bucket_name
        self.prefix = prefix.strip("/")
        self.s3_client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=Config(signature_version="s3v4"),
            region_name="auto"
        )

    def upload_file(
        self,
        task_id: str,
        file_name: str,
        file_source: Union[str, Path, bytes],
        content_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Uploads a file to Cloudflare R2 under prefix jobsearch/{task_id}/{file_name}.
        Generates a 7-day presigned URL for direct access.
        """
        key = f"{self.prefix}/{task_id}/{file_name}" if self.prefix else f"{task_id}/{file_name}"

        # Prepare body bytes and detect content type
        if isinstance(file_source, (str, Path)):
            source_path = Path(file_source)
            if not source_path.exists():
                raise FileNotFoundError(f"Source file {source_path} does not exist for upload.")
            body_bytes = source_path.read_bytes()
            if not content_type:
                guessed_type, _ = mimetypes.guess_type(str(source_path))
                content_type = guessed_type or "application/octet-stream"
        elif isinstance(file_source, bytes):
            body_bytes = file_source
            if not content_type:
                guessed_type, _ = mimetypes.guess_type(file_name)
                content_type = guessed_type or "application/octet-stream"
        else:
            raise ValueError(f"Unsupported file_source type: {type(file_source)}")

        logger.info("Uploading %s (%d bytes, %s) to R2 at %s...", file_name, len(body_bytes), content_type, key)
        self.s3_client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=body_bytes,
            ContentType=content_type
        )

        # Generate presigned access URL (7 days = 604800 seconds)
        presigned_url = self.s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=604800
        )

        public_url = f"{CLFR_PUB_BASE_URL.rstrip('/')}/{key}"

        return {
            "s3_key": key,
            "s3_url": presigned_url,
            "public_url": public_url,
            "file_name": file_name,
            "size_bytes": len(body_bytes),
            "content_type": content_type
        }

    def get_presigned_url(self, key: str, expires_in: int = 604800) -> str:
        """Generates a fresh presigned URL on demand for any permanent S3 key."""
        try:
            return self.s3_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=expires_in
            )
        except Exception as e:
            logger.warning("Failed to generate presigned URL for key '%s': %s", key, e)
            return ""

    def download_file(self, source_url_or_key: str, local_destination: Union[str, Path]) -> Path:
        """
        Downloads a file from Cloudflare R2 (key or URL) or any HTTP(S) URL to local disk.
        Useful when an incoming task provides a resume URL.
        """
        dest_path = Path(local_destination)
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        parsed = urllib.parse.urlparse(source_url_or_key)

        # Case 1: Plain S3 Key (e.g. "jobsearch/resumes/shubham.pdf" or "resumes/shubham.pdf")
        if not parsed.scheme or parsed.scheme == "s3":
            key = source_url_or_key.replace("s3://", "").lstrip("/")
            if "/" in key and not key.startswith(self.prefix):
                # Check if bucket is in the path
                parts = key.split("/", 1)
                if parts[0] == self.bucket_name:
                    key = parts[1]
            logger.info("Downloading S3 key '%s' from bucket '%s' to %s...", key, self.bucket_name, dest_path)
            self.s3_client.download_file(self.bucket_name, key, str(dest_path))
            return dest_path

        # Case 2: HTTP(S) URL (presigned R2 URL, public Cloudflare URL, or external URL)
        logger.info("Downloading file from URL '%s' to %s...", source_url_or_key, dest_path)
        req = urllib.request.Request(source_url_or_key, headers={"User-Agent": "JobApplicationSystem/2.0"})
        with urllib.request.urlopen(req, timeout=30) as response:
            dest_path.write_bytes(response.read())

        return dest_path
