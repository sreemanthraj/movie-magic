"""Repository factory that selects AWS DynamoDB/SNS or Local JSON backend."""

import logging

import boto3
from botocore.exceptions import BotoCoreError, NoCredentialsError

from config import Config
from services.aws_store import AwsStore
from services.local_store import LocalStore

logger = logging.getLogger(__name__)


def _aws_credentials_available():
    """Return True if boto3 can resolve IAM role or local AWS credentials."""
    try:
        sts = boto3.client("sts", region_name=Config.AWS_REGION)
        sts.get_caller_identity()
        return True
    except (NoCredentialsError, BotoCoreError, Exception) as exc:
        logger.info("AWS credentials not active (%s); falling back if in auto mode.", exc)
        return False


def create_store(mode=None):
    """Instantiate the configured storage backend."""
    selected = (mode or Config.STORAGE_BACKEND).lower()
    if selected == "local":
        return LocalStore()
    if selected == "aws":
        return AwsStore()
    if selected == "auto":
        if _aws_credentials_available():
            try:
                store = AwsStore()
                # Quick connectivity check against Movies table
                store.movies_table.table_status
                logger.info("Using AWS DynamoDB + SNS backend.")
                return store
            except Exception as exc:
                logger.warning("AWS DynamoDB unreachable (%s); using LocalStore.", exc)
        return LocalStore()
    raise ValueError(f"Unsupported STORAGE_BACKEND: {selected}")
