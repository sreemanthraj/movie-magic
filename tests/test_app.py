"""Automated test suite for Movie Magic."""

import os
import tempfile
import unittest
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

from app import create_app
from services.aws_store import AwsStore
from services.errors import ConflictError
from services.local_store import LocalStore


class MovieMagicEndToEndTests(unittest.TestCase):
    """End-to-end Flask + LocalStore tests."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "local_db.json")
        self.sns_log = os.path.join(self.tmpdir.name, "sns.log")
        self.store = LocalStore(data_file=self.db_path, sns_log_file=self.sns_log)
        self.app = create_app(store=self.store)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _register_and_login(self, email="alice@example.com", name="Alice"):
        res = self.client.post(
            "/register",
            data={
                "name": name,
                "email": email,
                "phone": "9876543210",
                "city": "Hyderabad",
                "password": "secret123",
                "confirm_password": "secret123",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        return res

    def test_health_and_movie_filters(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["backend"], "local")

        res = self.client.get("/api/movies?city=Hyderabad&genre=Sci-Fi")
        self.assertEqual(res.status_code, 200)
        payload = res.get_json()
        self.assertGreaterEqual(payload["count"], 1)
        titles = [m["title"] for m in payload["movies"]]
        self.assertIn("Interstellar", titles)

    def test_register_login_book_and_prevent_double_booking(self):
        self._register_and_login()

        # Book seats A1, E1 (Classic + VIP)
        res = self.client.post(
            "/book/mov-001/sh-001-hyd-1",
            data={"selected_seats": "A1,E1"},
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"CONFIRMED", res.data)
        self.assertIn(b"A1, E1", res.data)

        # Verify simulated SNS log contains confirmation
        with open(self.sns_log, "r", encoding="utf-8") as fh:
            sns_output = fh.read()
        self.assertIn("alice@example.com", sns_output)
        self.assertIn("Interstellar", sns_output)

        # Second user tries to book A1 on same show -> conflict
        self.client.post("/logout", follow_redirects=True)
        self._register_and_login(email="bob@example.com", name="Bob")
        conflict_res = self.client.post(
            "/book/mov-001/sh-001-hyd-1",
            data={"selected_seats": "A1"},
            follow_redirects=True,
        )
        self.assertEqual(conflict_res.status_code, 200)
        self.assertIn(b"already booked", conflict_res.data)

    def test_cancel_booking_releases_seats(self):
        self._register_and_login()
        self.client.post(
            "/book/mov-001/sh-001-hyd-1",
            data={"selected_seats": "F1,F2"},
            follow_redirects=True,
        )
        bookings = self.store.get_user_bookings("alice@example.com")
        self.assertEqual(len(bookings), 1)
        booking_id = bookings[0]["booking_id"]

        cancel_res = self.client.post(
            f"/booking/{booking_id}/cancel",
            follow_redirects=True,
        )
        self.assertEqual(cancel_res.status_code, 200)
        self.assertIn(b"CANCELLED", cancel_res.data)

        seats_res = self.client.get("/api/shows/mov-001/sh-001-hyd-1/seats")
        booked_seats = seats_res.get_json()["booked_seats"]
        self.assertNotIn("F1", booked_seats)
        self.assertNotIn("F2", booked_seats)

    def test_single_step_login_auto_creates_user_and_validates_password(self):
        # First-time login without prior registration creates account and logs in
        res = self.client.post(
            "/login",
            data={
                "email": "instant@example.com",
                "name": "Instant User",
                "password": "mypassword1",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Instant User", res.data)

        # Logout, then wrong password fails with 401
        self.client.post("/logout", follow_redirects=True)
        bad_res = self.client.post(
            "/login",
            data={"email": "instant@example.com", "password": "wrongpass"},
        )
        self.assertEqual(bad_res.status_code, 401)

        # Correct password logs back in
        good_res = self.client.post(
            "/login",
            data={"email": "instant@example.com", "password": "mypassword1"},
            follow_redirects=True,
        )
        self.assertEqual(good_res.status_code, 200)
        self.assertIn(b"Welcome back, Instant User", good_res.data)

    def test_stale_session_cookie_clears_and_allows_login(self):
        with self.client.session_transaction() as sess:
            sess["user_email"] = "deleted@example.com"
            sess["user_name"] = "Deleted"

        res = self.client.get("/login")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Sign in to Movie Magic", res.data)


class AwsStoreUnitTests(unittest.TestCase):
    """Mocked boto3 tests for DynamoDB conditional updates and SNS publish."""

    def test_aws_store_booking_and_sns_publish(self):
        mock_ddb = MagicMock()
        mock_sns = MagicMock()
        users_table = MagicMock()
        movies_table = MagicMock()
        bookings_table = MagicMock()

        mock_ddb.Table.side_effect = [users_table, movies_table, bookings_table]
        movies_table.get_item.return_value = {
            "Item": {
                "movie_id": "mov-001",
                "title": "Stellar Horizon",
                "language": "English",
                "certificate": "UA",
                "shows": {
                    "sh-001-hyd-1": {
                        "show_id": "sh-001-hyd-1",
                        "city": "Hyderabad",
                        "theater": "AMB Cinemas",
                        "screen": "Laser IMAX",
                        "show_date": "Today",
                        "show_time": "06:30 PM",
                        "price": 280,
                        "booked_seats": ["C4"],
                        "version": 1,
                    }
                },
            }
        }

        store = AwsStore(dynamodb_resource=mock_ddb, sns_client=mock_sns)
        store.sns_topic_arn = "arn:aws:sns:us-east-1:123456789012:MovieMagicBookingTopic"

        booking = store.book_seats(
            user={"email": "user@example.com", "name": "Test User"},
            movie_id="mov-001",
            show_id="sh-001-hyd-1",
            seats=["A1", "A2"],
            total_amount=560,
        )

        self.assertEqual(booking["status"], "CONFIRMED")
        self.assertEqual(booking["notification_status"], "SNS_PUBLISHED")
        movies_table.update_item.assert_called_once()
        bookings_table.put_item.assert_called_once()
        mock_sns.publish.assert_called_once()

    def test_aws_store_rejects_already_booked_seat(self):
        mock_ddb = MagicMock()
        mock_sns = MagicMock()
        users_table = MagicMock()
        movies_table = MagicMock()
        bookings_table = MagicMock()
        mock_ddb.Table.side_effect = [users_table, movies_table, bookings_table]

        movies_table.get_item.return_value = {
            "Item": {
                "movie_id": "mov-001",
                "title": "Stellar Horizon",
                "language": "English",
                "certificate": "UA",
                "shows": {
                    "sh-001-hyd-1": {
                        "show_id": "sh-001-hyd-1",
                        "city": "Hyderabad",
                        "theater": "AMB Cinemas",
                        "show_date": "Today",
                        "show_time": "06:30 PM",
                        "price": 280,
                        "booked_seats": ["C4"],
                        "version": 1,
                    }
                },
            }
        }

        store = AwsStore(dynamodb_resource=mock_ddb, sns_client=mock_sns)
        with self.assertRaises(ConflictError):
            store.book_seats(
                user={"email": "user@example.com", "name": "Test User"},
                movie_id="mov-001",
                show_id="sh-001-hyd-1",
                seats=["C4"],
                total_amount=280,
            )

    def test_aws_store_handles_optimistic_lock_conflict(self):
        mock_ddb = MagicMock()
        mock_sns = MagicMock()
        users_table = MagicMock()
        movies_table = MagicMock()
        bookings_table = MagicMock()
        mock_ddb.Table.side_effect = [users_table, movies_table, bookings_table]

        movies_table.get_item.return_value = {
            "Item": {
                "movie_id": "mov-001",
                "title": "Stellar Horizon",
                "language": "English",
                "certificate": "UA",
                "shows": {
                    "sh-001-hyd-1": {
                        "show_id": "sh-001-hyd-1",
                        "city": "Hyderabad",
                        "theater": "AMB Cinemas",
                        "screen": "Laser IMAX",
                        "show_date": "Today",
                        "show_time": "06:30 PM",
                        "price": 280,
                        "booked_seats": [],
                        "version": 1,
                    }
                },
            }
        }
        movies_table.update_item.side_effect = ClientError(
            {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Stale version"}},
            "UpdateItem",
        )

        store = AwsStore(dynamodb_resource=mock_ddb, sns_client=mock_sns)
        with self.assertRaises(ConflictError):
            store.book_seats(
                user={"email": "user@example.com", "name": "Test User"},
                movie_id="mov-001",
                show_id="sh-001-hyd-1",
                seats=["A1"],
                total_amount=280,
            )
        self.assertEqual(movies_table.update_item.call_count, 3)


if __name__ == "__main__":
    unittest.main()
