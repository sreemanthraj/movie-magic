"""Thread-safe JSON-backed local store and simulated SNS logger for local development/testing."""

from datetime import datetime, timezone
import json
import os
import threading
import uuid

from config import Config
from services.errors import ConflictError, NotFoundError, ValidationError
from services.seed_data import get_seed_movies


class LocalStore:
    """Local JSON storage backend mirroring the DynamoDB + SNS interface."""

    backend_name = "local"

    def __init__(self, data_file=None, sns_log_file=None):
        self.data_file = data_file or Config.LOCAL_DATA_FILE
        self.sns_log_file = sns_log_file or Config.LOCAL_SNS_LOG_FILE
        self._lock = threading.RLock()
        self._ensure_initialized()

    def _ensure_initialized(self):
        os.makedirs(os.path.dirname(self.data_file), exist_ok=True)
        os.makedirs(os.path.dirname(self.sns_log_file), exist_ok=True)
        with self._lock:
            if not os.path.exists(self.data_file):
                initial = {
                    "users": {},
                    "movies": {m["movie_id"]: m for m in get_seed_movies()},
                    "bookings": {},
                }
                self._write_db(initial)

    def _read_db(self):
        with open(self.data_file, "r", encoding="utf-8") as fh:
            return json.load(fh)

    def _write_db(self, data):
        tmp_path = f"{self.data_file}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_path, self.data_file)

    def _log_sns(self, subject, message, recipient_email):
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = (
            f"[{timestamp}] SIMULATED_SNS | To: {recipient_email} | Subject: {subject}\n"
            f"{message}\n"
            f"{'-' * 72}\n"
        )
        with open(self.sns_log_file, "a", encoding="utf-8") as fh:
            fh.write(entry)
        return "SIMULATED_SENT"

    def get_user(self, email):
        normalized = email.strip().lower()
        with self._lock:
            db = self._read_db()
            return db["users"].get(normalized)

    def create_user(self, user_data):
        normalized = user_data["email"].strip().lower()
        with self._lock:
            db = self._read_db()
            if normalized in db["users"]:
                raise ConflictError("An account with this email already exists.")
            record = {
                "email": normalized,
                "name": user_data["name"].strip(),
                "phone": user_data.get("phone", "").strip(),
                "city": user_data.get("city", "").strip(),
                "password_hash": user_data["password_hash"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "sns_subscription": "SIMULATED_SUBSCRIBED",
            }
            db["users"][normalized] = record
            self._write_db(db)
            return record

    def list_movies(self, city=None, genre=None, query=None):
        with self._lock:
            db = self._read_db()
            movies = list(db["movies"].values())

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
        with self._lock:
            db = self._read_db()
            return db["movies"].get(movie_id)

    def get_filters(self):
        with self._lock:
            db = self._read_db()
            movies = list(db["movies"].values())
        cities = sorted({city for m in movies for city in m.get("cities", [])})
        genres = sorted({m.get("genre") for m in movies if m.get("genre")})
        return {"cities": cities, "genres": genres}

    def book_seats(self, user, movie_id, show_id, seats, total_amount):
        if not seats:
            raise ValidationError("Please select at least one seat.")

        with self._lock:
            db = self._read_db()
            movie = db["movies"].get(movie_id)
            if not movie:
                raise NotFoundError("Selected movie was not found.")

            show = movie.get("shows", {}).get(show_id)
            if not show:
                raise NotFoundError("Selected showtime was not found.")

            already_booked = set(show.get("booked_seats", []))
            requested = [s.strip().upper() for s in seats]
            conflicts = sorted(already_booked.intersection(requested))
            if conflicts:
                raise ConflictError(
                    f"Seat(s) {', '.join(conflicts)} are already booked. Please choose other seats."
                )

            show["booked_seats"] = sorted(already_booked.union(requested))
            show["version"] = int(show.get("version", 1)) + 1

            booking_id = f"MM-{uuid.uuid4().hex[:8].upper()}"
            booked_at = datetime.now(timezone.utc).isoformat()

            subject = f"Movie Magic Booking Confirmed: {movie['title']} ({booking_id})"
            message = (
                f"Hello {user['name']},\n\n"
                f"Your Movie Magic ticket booking is confirmed!\n\n"
                f"Booking ID : {booking_id}\n"
                f"Movie      : {movie['title']} ({movie['language']} | {movie['certificate']})\n"
                f"Theater    : {show['theater']} ({show['screen']})\n"
                f"City       : {show['city']}\n"
                f"Showtime   : {show['show_date']} at {show['show_time']}\n"
                f"Seats      : {', '.join(sorted(requested))}\n"
                f"Total Paid : INR {total_amount}\n\n"
                f"Show this Booking ID at the theater entrance. Enjoy the movie!"
            )
            notification_status = self._log_sns(subject, message, user["email"])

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
                "seats": sorted(requested),
                "total_amount": int(total_amount),
                "status": "CONFIRMED",
                "booked_at": booked_at,
                "notification_status": notification_status,
            }
            db["bookings"][booking_id] = booking
            self._write_db(db)
            return booking

    def get_user_bookings(self, email):
        normalized = email.strip().lower()
        with self._lock:
            db = self._read_db()
            items = [
                b for b in db["bookings"].values() if b.get("user_email") == normalized
            ]
        items.sort(key=lambda b: b.get("booked_at", ""), reverse=True)
        return items

    def get_booking(self, booking_id):
        with self._lock:
            db = self._read_db()
            return db["bookings"].get(booking_id)

    def cancel_booking(self, booking_id, user_email):
        normalized = user_email.strip().lower()
        with self._lock:
            db = self._read_db()
            booking = db["bookings"].get(booking_id)
            if not booking or booking.get("user_email") != normalized:
                raise NotFoundError("Booking not found.")
            if booking.get("status") == "CANCELLED":
                return booking

            movie = db["movies"].get(booking["movie_id"])
            if movie and booking["show_id"] in movie.get("shows", {}):
                show = movie["shows"][booking["show_id"]]
                released = set(booking.get("seats", []))
                show["booked_seats"] = [
                    s for s in show.get("booked_seats", []) if s not in released
                ]
                show["version"] = int(show.get("version", 1)) + 1

            booking["status"] = "CANCELLED"
            booking["cancelled_at"] = datetime.now(timezone.utc).isoformat()
            self._log_sns(
                f"Movie Magic Booking Cancelled: {booking['movie_title']} ({booking_id})",
                (
                    f"Hello {booking['user_name']},\n\n"
                    f"Your booking {booking_id} for {booking['movie_title']} "
                    f"({booking['show_date']} {booking['show_time']}) has been cancelled "
                    f"and seats {', '.join(booking['seats'])} have been released."
                ),
                normalized,
            )
            self._write_db(db)
            return booking
