"""End-to-end API tests using temporary SQLite and upload storage."""

import io
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

import database


TEST_ROOT = tempfile.TemporaryDirectory()
database.DATABASE_PATH = Path(TEST_ROOT.name) / "module-import.sqlite"

from app import create_app  # noqa: E402


class MarketplaceApiTests(unittest.TestCase):
    def setUp(self):
        self.case_directory = Path(TEST_ROOT.name) / uuid.uuid4().hex
        self.case_directory.mkdir()
        self.addCleanup(shutil.rmtree, self.case_directory, True)
        database.DATABASE_PATH = self.case_directory / "marketplace.sqlite"
        self.app = create_app()
        self.app.config.update(
            TESTING=True,
            UPLOAD_FOLDER=str(self.case_directory / "fish_uploads"),
            AUDIO_UPLOAD_FOLDER=str(self.case_directory / "audio_uploads"),
        )
        self.client = self.app.test_client()

    def register_and_login(self, client, role):
        email = f"{uuid.uuid4().hex}@example.com"
        response = client.post(
            "/api/register",
            json={
                "name": "Test User",
                "email": email,
                "phone": "",
                "password": "test-password-123",
                "role": role,
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        user_id = response.get_json()["user"]["user_id"]
        login = client.post(
            "/api/login", json={"email": email, "password": "test-password-123"}
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        return user_id

    def test_registration_login_and_profile(self):
        email = f"{uuid.uuid4().hex}@example.com"
        response = self.client.post(
            "/api/register",
            json={
                "name": "Customer",
                "email": email,
                "phone": "",
                "password": "test-password-123",
                "role": "customer",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password_hash", response.get_json()["user"])

        connection = database.get_db_connection()
        stored_hash = connection.execute(
            "SELECT password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()["password_hash"]
        connection.close()
        self.assertNotEqual(stored_hash, "test-password-123")
        self.assertEqual(
            self.client.post(
                "/api/login", json={"email": email, "password": "test-password-123"}
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/users/profile").status_code, 200)
        self.assertEqual(self.app.test_client().get("/api/users/profile").status_code, 401)

    def test_fisherman_listing_and_search(self):
        self.register_and_login(self.client, "fisherman")
        listing = self.client.post(
            "/api/fish",
            json={
                "fish_name": "Mackerel",
                "quantity": 4,
                "price": 200,
                "availability_date": "2026-12-06",
                "availability_time": "16:30",
            },
        )
        self.assertEqual(listing.status_code, 201, listing.get_json())
        fish_id = listing.get_json()["fish"]["fish_id"]
        result = self.client.get(
            "/api/fish/search?q=mack&max_price=250&availability_date=2026-12-06"
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["count"], 1)
        self.assertEqual(self.client.get("/api/fish/search?min_price=bad").status_code, 400)
        self.assertEqual(
            self.client.put(f"/api/fish/{fish_id}", json={"price": 225}).status_code,
            200,
        )
        self.assertEqual(self.client.delete(f"/api/fish/{fish_id}").status_code, 200)

    def test_customer_checkout_cancellation_and_fisherman_status(self):
        seller = self.app.test_client()
        self.register_and_login(seller, "fisherman")
        fish = seller.post(
            "/api/fish", json={"fish_name": "Cod", "quantity": 2, "price": 100}
        ).get_json()["fish"]

        customer = self.app.test_client()
        self.register_and_login(customer, "customer")
        order_response = customer.post(
            "/api/orders", json={"items": [{"fish_id": fish["fish_id"], "quantity": 2}]}
        )
        self.assertEqual(order_response.status_code, 201, order_response.get_json())
        order_id = order_response.get_json()["order"]["order_id"]
        connection = database.get_db_connection()
        stock = connection.execute(
            "SELECT quantity, status FROM fish_listings WHERE fish_id = ?",
            (fish["fish_id"],),
        ).fetchone()
        connection.close()
        self.assertEqual((stock["quantity"], stock["status"]), (0, "sold"))
        self.assertEqual(
            customer.put(
                f"/api/orders/{order_id}/status", json={"order_status": "cancelled"}
            ).status_code,
            200,
        )
        connection = database.get_db_connection()
        stock = connection.execute(
            "SELECT quantity, status FROM fish_listings WHERE fish_id = ?",
            (fish["fish_id"],),
        ).fetchone()
        connection.close()
        self.assertEqual((stock["quantity"], stock["status"]), (2, "available"))

        next_order = customer.post(
            "/api/orders", json={"items": [{"fish_id": fish["fish_id"], "quantity": 1}]}
        ).get_json()["order"]
        self.assertEqual(
            seller.put(
                f"/api/orders/{next_order['order_id']}/status",
                json={"order_status": "confirmed"},
            ).status_code,
            200,
        )
        self.assertEqual(
            seller.put(
                f"/api/orders/{next_order['order_id']}/status",
                json={"order_status": "completed"},
            ).status_code,
            200,
        )

    def test_private_messages_and_audio(self):
        sender = self.app.test_client()
        sender_id = self.register_and_login(sender, "customer")
        recipient = self.app.test_client()
        recipient_id = self.register_and_login(recipient, "customer")
        self.assertEqual(
            sender.post(
                "/api/messages", json={"receiver_id": recipient_id, "message_text": "Hello"}
            ).status_code,
            201,
        )
        self.assertEqual(
            recipient.get(f"/api/messages?with_user={sender_id}").get_json()["count"], 1
        )

        original_audio = b"ID3" + b"original recording bytes"
        audio_response = sender.post(
            "/api/messages/audio",
            data={
                "receiver_id": str(recipient_id),
                "message_type": "audio",
                "audio": (io.BytesIO(original_audio), "recording.mp3"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(audio_response.status_code, 201, audio_response.get_json())
        audio_message = audio_response.get_json()["message"]
        self.assertIsNone(audio_message["message_text"])
        audio_download = recipient.get(audio_message["audio_url"])
        self.assertEqual(audio_download.data, original_audio)
        audio_download.close()

        outsider = self.app.test_client()
        self.register_and_login(outsider, "customer")
        self.assertEqual(outsider.get(audio_message["audio_url"]).status_code, 404)

    def test_cors_is_limited_to_configured_frontend(self):
        self.app.config["FRONTEND_ORIGIN"] = "http://127.0.0.1:5500"
        allowed = self.client.get(
            "/api/health", headers={"Origin": "http://127.0.0.1:5500"}
        )
        self.assertEqual(
            allowed.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:5500"
        )
        denied = self.client.get(
            "/api/health", headers={"Origin": "http://example.com"}
        )
        self.assertIsNone(denied.headers.get("Access-Control-Allow-Origin"))


if __name__ == "__main__":
    unittest.main()

