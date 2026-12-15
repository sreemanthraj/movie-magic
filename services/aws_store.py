"""AWS DynamoDB + Amazon SNS storage backend for Movie Magic."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
import uuid

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from config import Config
from services.errors import ConflictError, NotFoundError, ValidationError

logger = logging.getLogger(__name__)


def _to_native(value):
    """Recursively convert DynamoDB Decimal values to int or float."""
    if isinstance(value, list):
        return [_to_native(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_native(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    return value


class AwsStore:
    """Production cloud backend powered by Amazon DynamoDB and Amazon SNS."""

    backend_name = "aws"

    def __init__(self, dynamodb_resource=None, sns_client=None):
        self.dynamodb = dynamodb_resource or boto3.resource(
            "dynamodb", region_name=Config.AWS_REGION
        )
        self.sns = sns_client or boto3.client("sns", region_name=Config.AWS_REGION)
        self.users_table = self.dynamodb.Table(Config.DYNAMODB_USERS_TABLE)
        self.movies_table = self.dynamodb.Table(Config.DYNAMODB_MOVIES_TABLE)
        self.bookings_table = self.dynamodb.Table(Config.DYNAMODB_BOOKINGS_TABLE)
        self.sns_topic_arn = Config.SNS_TOPIC_ARN

    def _subscribe_user_sns(self, email):
        """Subscribe user email to the SNS topic with a recipient filter policy."""
        if not self.sns_topic_arn:
            return "SNS_TOPIC_UNCONFIGURED"
        try:
            self.sns.subscribe(
                TopicArn=self.sns_topic_arn,
                Protocol="email",
                Endpoint=email,
                Attributes={
                    "FilterPolicy": json.dumps({"recipient_email": [email]})
                },
            )
            return "PENDING_EMAIL_CONFIRMATION"
        except ClientError as exc:
            logger.warning("SNS subscribe failed for %s: %s", email, exc)
            return "SUBSCRIBE_SKIPPED"

    def _publish_sns(self, subject, message, recipient_email):
        """Publish booking confirmation or cancellation email via Amazon SNS."""
        if not self.sns_topic_arn:
            logger.warning("SNS_TOPIC_ARN is not configured; skipping SNS publish.")
            return "SNS_TOPIC_UNCONFIGURED"
        try:
            self.sns.publish(
                TopicArn=self.sns_topic_arn,
                Subject=subject[:100],
                Message=message,
                MessageAttributes={
                    "recipient_email": {
                        "DataType": "String",
                        "StringValue": recipient_email,
                    }
                },
            )
            return "SNS_PUBLISHED"
        except ClientError as exc:
            logger.error("SNS publish failed for %s: %s", recipient_email, exc)
            return "SNS_ERROR"

    def get_user(self, email):
        normalized = email.strip().lower()
        response = self.users_table.get_item(Key={"email": normalized})
        item = response.get("Item")
        return _to_native(item) if item else None

    def create_user(self, user_data):
        normalized = user_data["email"].strip().lower()
        sns_status = self._subscribe_user_sns(normalized)
        record = {
            "email": normalized,
            "name": user_data["name"].strip(),
            "phone": user_data.get("phone", "").strip(),
            "city": user_data.get("city", "").strip(),
            "password_hash": user_data["password_hash"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "sns_subscription": sns_status,
        }
        try:
            self.users_table.put_item(
                Item=record,
                ConditionExpression="attribute_not_exists(email)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError("An account with this email already exists.") from exc
            raise
        return record

    def _scan_all_movies(self):
        items = []
        response = self.movies_table.scan()
        items.extend(response.get("Items", []))
        while "LastEvaluatedKey" in response:
            response = self.movies_table.scan(
                ExclusiveStartKey=response["LastEvaluatedKey"]
            )
            items.extend(response.get("Items", []))
        return [_to_native(item) for item in items]

    def list_movies(self, city=None, genre=None, query=None):
        movies = self._scan_all_movies()
        city_q = (city or "").strip().lower()
        genre_q = (genre or "").strip().lower()
        text_q = (query or "").strip().lower()

        filtered = []
        for movie in movies:
            if city_q and not any(c.lower() == city_q for c in movie.get("cities", [])):
                continue
            if genre_q and movie.get("genre", "").lower() != genre_q:
                continue
            if text_q:
                haystack = " ".join(
                    [
                        movie.get("title", ""),
                        movie.get("genre", ""),
                        movie.get("language", ""),
                        movie.get("description", ""),
                    ]
                ).lower()
                if text_q not in haystack:
                    continue
            filtered.append(movie)

        filtered.sort(key=lambda m: (int(m.get("display_order", 100)), m.get("title", "")))
        return filtered

    def get_movie(self, movie_id):
        response = self.movies_table.get_item(Key={"movie_id": movie_id})
        item = response.get("Item")
        return _to_native(item) if item else None

    def get_filters(self):
        movies = self._scan_all_movies()
        cities = sorted({city for m in movies for city in m.get("cities", [])})
        genres = sorted({m.get("genre") for m in movies if m.get("genre")})
        return {"cities": cities, "genres": genres}

    def book_seats(self, user, movie_id, show_id, seats, total_amount):
        if not seats:
            raise ValidationError("Please select at least one seat.")

        requested = sorted({s.strip().upper() for s in seats})

        # Optimistic concurrency loop to prevent double-booking on busy releases
        max_attempts = 3
        movie = None
        show = None
        for attempt in range(max_attempts):
            movie = self.get_movie(movie_id)
            if not movie:
                raise NotFoundError("Selected movie was not found.")

            show = movie.get("shows", {}).get(show_id)
            if not show:
                raise NotFoundError("Selected showtime was not found.")

            already_booked = set(show.get("booked_seats", []))
            conflicts = sorted(already_booked.intersection(requested))
            if conflicts:
                raise ConflictError(
                    f"Seat(s) {', '.join(conflicts)} are already booked. Please choose other seats."
                )

            expected_version = int(show.get("version", 1))
            try:
                self.movies_table.update_item(
                    Key={"movie_id": movie_id},
                    UpdateExpression=(
                        "SET shows.#sid.booked_seats = list_append(shows.#sid.booked_seats, :new_seats), "
                        "shows.#sid.#ver = shows.#sid.#ver + :one"
                    ),
                    ConditionExpression="attribute_exists(shows.#sid) AND shows.#sid.#ver = :expected_ver",
                    ExpressionAttributeNames={
                        "#sid": show_id,
                        "#ver": "version",
                    },
                    ExpressionAttributeValues={
                        ":new_seats": requested,
                        ":one": 1,
                        ":expected_ver": expected_version,
                    },
                )
                break
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                    if attempt == max_attempts - 1:
                        raise ConflictError(
                            "High booking traffic detected. Please review seat availability and try again."
                        ) from exc
                    continue
                raise

        booking_id = f"MM-{uuid.uuid4().hex[:8].upper()}"
        booked_at = datetime.now(timezone.utc).isoformat()

        subject = f"Movie Magic Booking Confirmed: {movie['title']} ({booking_id})"
        message = (
            f"Hello {user['name']},\n\n"
            f"Your Movie Magic ticket booking is confirmed!\n\n"
            f"Booking ID : {booking_id}\n"
            f"Movie      : {movie['title']} ({movie['language']} | {movie['certificate']})\n"
            f"Theater    : {show['theater']} ({show.get('screen', 'Main Screen')})\n"
            f"City       : {show['city']}\n"
            f"Showtime   : {show['show_date']} at {show['show_time']}\n"
            f"Seats      : {', '.join(requested)}\n"
            f"Total Paid : INR {int(total_amount)}\n\n"
            f"Please present Booking ID {booking_id} at the theater entrance. Enjoy the show!"
        )
        notification_status = self._publish_sns(subject, message, user["email"])

        booking = {
            "booking_id": booking_id,
            "user_email": user["email"],
            "user_name": user["name"],
            "movie_id": movie_id,
            "movie_title": movie["title"],
            "city": show["city"],
            "theater": show["theater"],
            "screen": show.get("screen", "Main Screen"),
            "show_id": show_id,
            "show_date": show["show_date"],
            "show_time": show["show_time"],
            "seats": requested,
            "total_amount": int(total_amount),
            "status": "CONFIRMED",
            "booked_at": booked_at,
            "notification_status": notification_status,
        }
        self.bookings_table.put_item(Item=booking)
        return booking

    def get_user_bookings(self, email):
        normalized = email.strip().lower()
        try:
            response = self.bookings_table.query(
                IndexName="user_email-index",
                KeyConditionExpression=Key("user_email").eq(normalized),
            )
            items = [_to_native(i) for i in response.get("Items", [])]
        except ClientError:
            # Fallback to scan if GSI has not been provisioned yet
            response = self.bookings_table.scan(
                FilterExpression=Key("user_email").eq(normalized)
            )
            items = [_to_native(i) for i in response.get("Items", [])]
        items.sort(key=lambda b: b.get("booked_at", ""), reverse=True)
        return items

    def get_booking(self, booking_id):
        response = self.bookings_table.get_item(Key={"booking_id": booking_id})
        item = response.get("Item")
        return _to_native(item) if item else None

    def cancel_booking(self, booking_id, user_email):
        normalized = user_email.strip().lower()
        booking = self.get_booking(booking_id)
        if not booking or booking.get("user_email") != normalized:
            raise NotFoundError("Booking not found.")
        if booking.get("status") == "CANCELLED":
            return booking

        released = set(booking.get("seats", []))
        for attempt in range(3):
            movie = self.get_movie(booking["movie_id"])
            if not movie or booking["show_id"] not in movie.get("shows", {}):
                break
            show = movie["shows"][booking["show_id"]]
            expected_version = int(show.get("version", 1))
            updated_seats = [s for s in show.get("booked_seats", []) if s not in released]
            try:
                self.movies_table.update_item(
                    Key={"movie_id": booking["movie_id"]},
                    UpdateExpression=(
                        "SET shows.#sid.booked_seats = :updated_seats, "
                        "shows.#sid.#ver = shows.#sid.#ver + :one"
                    ),
                    ConditionExpression="attribute_exists(shows.#sid) AND shows.#sid.#ver = :expected_ver",
                    ExpressionAttributeNames={"#sid": booking["show_id"], "#ver": "version"},
                    ExpressionAttributeValues={
                        ":updated_seats": updated_seats,
                        ":one": 1,
                        ":expected_ver": expected_version,
                    },
                )
                break
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ConditionalCheckFailedException" and attempt < 2:
                    continue
                raise

        cancelled_at = datetime.now(timezone.utc).isoformat()
        self.bookings_table.update_item(
            Key={"booking_id": booking_id},
            UpdateExpression="SET #st = :cancelled, cancelled_at = :ts",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={":cancelled": "CANCELLED", ":ts": cancelled_at},
        )

        self._publish_sns(
            f"Movie Magic Booking Cancelled: {booking['movie_title']} ({booking_id})",
            (
                f"Hello {booking['user_name']},\n\n"
                f"Your booking {booking_id} for {booking['movie_title']} "
                f"({booking['show_date']} at {booking['show_time']}) has been cancelled.\n"
                f"Released seats: {', '.join(booking.get('seats', []))}"
            ),
            normalized,
        )
        booking["status"] = "CANCELLED"
        booking["cancelled_at"] = cancelled_at
        return booking
