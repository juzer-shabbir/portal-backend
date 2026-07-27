"""
Creates the configured storage bucket if it doesn't already exist.

S3Boto3Storage assumes the bucket already exists — it won't create one for
you. Run this once after `docker compose up` on a fresh MinIO volume:

    uv run manage.py ensure_bucket
"""

import boto3
from botocore.exceptions import ClientError
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the MinIO/S3 bucket configured in settings if it doesn't exist."

    def handle(self, *args, **options):
        client = boto3.client(
            "s3",
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        bucket = settings.AWS_STORAGE_BUCKET_NAME

        try:
            client.head_bucket(Bucket=bucket)
            self.stdout.write(self.style.SUCCESS(f"Bucket '{bucket}' already exists."))
            return
        except ClientError:
            pass  # doesn't exist (or isn't reachable this way) — try to create it

        client.create_bucket(Bucket=bucket)

        # Don't trust create_bucket()'s lack of an exception on its own —
        # a flaky connection can let this call return without the bucket
        # actually existing. Verify with a follow-up head_bucket.
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError as exc:
            raise CommandError(
                f"create_bucket() for '{bucket}' did not raise, but the bucket "
                f"still isn't reachable afterward ({exc}). Check MinIO connectivity "
                f"and retry."
            )

        self.stdout.write(self.style.SUCCESS(f"Created bucket '{bucket}'."))
