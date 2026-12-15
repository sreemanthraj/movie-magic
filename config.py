"""Application configuration for Movie Magic."""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Central configuration loaded from environment variables."""

    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "movie-magic-dev-secret-change-in-prod")
    PORT = int(os.environ.get("PORT", "5000"))
    DEBUG = os.environ.get("FLASK_ENV", "development").lower() == "development"

    # Storage backend: "local", "aws", or "auto"
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "auto").lower()

    # AWS Configuration
    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    DYNAMODB_USERS_TABLE = os.environ.get("DYNAMODB_USERS_TABLE", "MovieMagic_Users")
    DYNAMODB_MOVIES_TABLE = os.environ.get("DYNAMODB_MOVIES_TABLE", "MovieMagic_Movies")
    DYNAMODB_BOOKINGS_TABLE = os.environ.get("DYNAMODB_BOOKINGS_TABLE", "MovieMagic_Bookings")
    SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

    # Local fallback files (used when STORAGE_BACKEND=local or AWS is unavailable in auto mode)
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    LOCAL_DATA_FILE = os.path.join(BASE_DIR, "data", "local_db.json")
    LOCAL_SNS_LOG_FILE = os.path.join(BASE_DIR, "logs", "sns_notifications.log")

    # Seat layout defaults
    SEAT_ROWS = ["A", "B", "C", "D", "E", "F"]
    SEATS_PER_ROW = 10
    VIP_ROWS = {"E", "F"}
    VIP_SURCHARGE = 80
