"""End-to-end API tests using temporary SQLite and upload storage."""

import io
import json
import sqlite3
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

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

    def test_tulu_voice_only_listing_needs_no_fish_fields(self):
        fisherman = self.app.test_client()
        self.register_and_login(fisherman, "fisherman")
        recording = b"\x1a\x45\xdf\xa3" + b"Tulu voice recording"
        response = fisherman.post(
            "/api/fish/voice-only",
            data={"audio": (io.BytesIO(recording), "tulu-catch.webm")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        listing = response.get_json()["fish"]
        self.assertTrue(listing["voice_only"])
        self.assertEqual(listing["quantity"], 0)
        self.assertEqual(listing["price"], 0)
        self.assertNotIn("voice_audio_path", listing)
        photo_upload = fisherman.post(
            f"/api/fish/{listing['fish_id']}/image",
            data={"image": (io.BytesIO(b"\x89PNG\r\n\x1a\nphoto bytes"), "tulu-catch.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(photo_upload.status_code, 200, photo_upload.get_json())

        customer = self.app.test_client()
        self.register_and_login(customer, "customer")
        marketplace = customer.get("/api/fish").get_json()
        self.assertEqual(marketplace["count"], 1)
        public_listing = marketplace["fish"][0]
        self.assertTrue(public_listing["voice_only"])
        self.assertTrue(public_listing["voice_audio_url"])
        self.assertTrue(public_listing["image_path"])
        self.assertNotIn("voice_audio_path", public_listing)
        playback = customer.get(public_listing["voice_audio_url"])
        self.assertEqual(playback.data, recording)
        playback.close()
        customer_photo = customer.get(f"/api/fish/{listing['fish_id']}/image")
        self.assertEqual(customer_photo.status_code, 200)
        customer_photo.close()

        failed_order = customer.post(
            "/api/orders",
            json={"items": [{"fish_id": listing["fish_id"], "quantity": 0.1}]},
        )
        self.assertEqual(failed_order.status_code, 409)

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
        customer_orders = customer.get("/api/orders").get_json()["orders"]
        self.assertEqual(customer_orders[0]["order_status"], "completed")

    def test_order_participant_access_rejection_and_order_photo(self):
        seller = self.app.test_client()
        seller_id = self.register_and_login(seller, "fisherman")
        fish = seller.post(
            "/api/fish", json={"fish_name": "Mackerel", "quantity": 2, "price": 250}
        ).get_json()["fish"]
        photo_response = seller.post(
            f"/api/fish/{fish['fish_id']}/image",
            data={"image": (io.BytesIO(b"\x89PNG\r\n\x1a\nimage-bytes"), "catch.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(photo_response.status_code, 200, photo_response.get_json())

        customer = self.app.test_client()
        customer_id = self.register_and_login(customer, "customer")
        order_response = customer.post(
            "/api/orders", json={"items": [{"fish_id": fish["fish_id"], "quantity": 2}]}
        )
        self.assertEqual(order_response.status_code, 201, order_response.get_json())
        order_id = order_response.get_json()["order"]["order_id"]

        seller_orders = seller.get("/api/orders").get_json()["orders"]
        self.assertEqual(seller_orders[0]["order_id"], order_id)
        self.assertEqual(seller_orders[0]["customer_name"], "Test User")

        order_for_customer = customer.get(f"/api/orders/{order_id}").get_json()["order"]
        self.assertEqual(order_for_customer["items"][0]["fisherman_id"], seller_id)
        self.assertEqual(order_for_customer["items"][0]["fisherman_name"], "Test User")
        self.assertTrue(order_for_customer["items"][0]["image_path"])
        buyer_photo = customer.get(f"/api/fish/{fish['fish_id']}/image")
        self.assertEqual(buyer_photo.status_code, 200)
        buyer_photo.close()

        outsider = self.app.test_client()
        self.register_and_login(outsider, "customer")
        self.assertEqual(outsider.get("/api/orders").get_json()["count"], 0)
        self.assertEqual(outsider.get(f"/api/orders/{order_id}").status_code, 404)
        self.assertEqual(outsider.get(f"/api/fish/{fish['fish_id']}/image").status_code, 404)
        self.assertEqual(
            customer.put(
                f"/api/orders/{order_id}/status", json={"order_status": "confirmed"}
            ).status_code,
            400,
        )

        other_seller = self.app.test_client()
        self.register_and_login(other_seller, "fisherman")
        self.assertEqual(other_seller.get("/api/orders").get_json()["count"], 0)
        self.assertEqual(other_seller.get(f"/api/orders/{order_id}").status_code, 404)
        self.assertEqual(
            other_seller.put(
                f"/api/orders/{order_id}/status", json={"order_status": "rejected"}
            ).status_code,
            404,
        )

        reject_response = seller.put(
            f"/api/orders/{order_id}/status", json={"order_status": "rejected"}
        )
        self.assertEqual(reject_response.status_code, 200, reject_response.get_json())
        self.assertEqual(reject_response.get_json()["order"]["order_status"], "rejected")
        self.assertEqual(
            customer.get(f"/api/orders/{order_id}").get_json()["order"]["order_status"],
            "rejected",
        )
        connection = database.get_db_connection()
        restored = connection.execute(
            "SELECT quantity, status FROM fish_listings WHERE fish_id = ?", (fish["fish_id"],)
        ).fetchone()
        connection.close()
        self.assertEqual((restored["quantity"], restored["status"]), (2, "available"))
        self.assertEqual(
            seller.put(
                f"/api/orders/{order_id}/status", json={"order_status": "confirmed"}
            ).status_code,
            400,
        )

    def test_order_status_migration_preserves_existing_data(self):
        migration_path = Path(TEST_ROOT.name) / f"{uuid.uuid4().hex}-old-orders.sqlite"
        connection = sqlite3.connect(migration_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE fish_listings (fish_id INTEGER PRIMARY KEY);
            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                total_amount REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
                order_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (order_status IN ('pending', 'confirmed', 'completed', 'cancelled')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES users(user_id) ON DELETE RESTRICT
            );
            CREATE TABLE order_items (
                order_item_id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL,
                fish_id INTEGER NOT NULL,
                quantity REAL NOT NULL,
                price REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
                FOREIGN KEY (fish_id) REFERENCES fish_listings(fish_id) ON DELETE RESTRICT
            );
            INSERT INTO users (user_id, name) VALUES (1, 'Customer');
            INSERT INTO fish_listings (fish_id) VALUES (1);
            INSERT INTO orders (order_id, customer_id, total_amount) VALUES (7, 1, 500);
            INSERT INTO order_items (order_item_id, order_id, fish_id, quantity, price)
                VALUES (9, 7, 1, 2, 250);
            """
        )
        connection.commit()
        database.migrate_order_status_constraint(connection)
        migrated_order = connection.execute(
            "SELECT order_id, customer_id, total_amount FROM orders WHERE order_id = 7"
        ).fetchone()
        migrated_item = connection.execute(
            "SELECT order_item_id, order_id, fish_id FROM order_items WHERE order_item_id = 9"
        ).fetchone()
        self.assertEqual(tuple(migrated_order), (7, 1, 500))
        self.assertEqual(tuple(migrated_item), (9, 7, 1))
        connection.execute("UPDATE orders SET order_status = 'rejected' WHERE order_id = 7")
        connection.commit()
        self.assertEqual(
            connection.execute("PRAGMA foreign_key_check").fetchall(), []
        )
        connection.close()

    def test_private_messages_and_audio(self):
        sender = self.app.test_client()
        sender_id = self.register_and_login(sender, "customer")
        recipient = self.app.test_client()
        recipient_id = self.register_and_login(recipient, "customer")
        text_response = sender.post(
                "/api/messages", json={"receiver_id": recipient_id, "message_text": "Hello"}
            )
        self.assertEqual(text_response.status_code, 201, text_response.get_json())
        self.assertEqual(
            recipient.get(f"/api/messages?with_user={sender_id}").get_json()["count"], 1
        )
        notifications = recipient.get("/api/notifications").get_json()
        self.assertEqual(notifications["unread_count"], 1)
        self.assertEqual(notifications["notifications"][0]["reference_type"], "message")
        self.assertEqual(notifications["notifications"][0]["reference_id"], text_response.get_json()["message"]["message_id"])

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
        notification_response = recipient.get("/api/notifications")
        notifications = notification_response.get_json()["notifications"]
        self.assertEqual(notification_response.get_json()["unread_count"], 2)
        self.assertEqual(notifications[0]["notification_type"], "voice_message")
        self.assertEqual(notifications[0]["reference_id"], audio_message["message_id"])
        self.assertIsNone(audio_message["message_text"])
        audio_download = recipient.get(audio_message["audio_url"])
        self.assertEqual(audio_download.data, original_audio)
        audio_download.close()

        outsider = self.app.test_client()
        self.register_and_login(outsider, "customer")
        self.assertEqual(outsider.get(audio_message["audio_url"]).status_code, 404)
        notification_id = notifications[0]["notification_id"]
        self.assertEqual(outsider.patch(f"/api/notifications/{notification_id}/read").status_code, 404)
        self.assertEqual(outsider.get("/api/notifications").get_json()["unread_count"], 0)
        self.assertEqual(recipient.patch(f"/api/notifications/{notification_id}/read").status_code, 200)
        self.assertEqual(recipient.get("/api/notifications/unread-count").get_json()["unread_count"], 1)
        self.assertEqual(recipient.patch("/api/notifications/read-all").get_json()["updated"], 1)
        self.assertEqual(recipient.get("/api/notifications").get_json()["unread_count"], 0)

    def test_order_notifications_follow_committed_order_events(self):
        seller = self.app.test_client()
        seller_id = self.register_and_login(seller, "fisherman")
        fish = seller.post(
            "/api/fish", json={"fish_name": "Mackerel", "quantity": 4, "price": 300}
        ).get_json()["fish"]
        customer = self.app.test_client()
        customer_id = self.register_and_login(customer, "customer")
        order = customer.post(
            "/api/orders", json={"items": [{"fish_id": fish["fish_id"], "quantity": 2}]}
        ).get_json()["order"]

        seller_notifications = seller.get("/api/notifications").get_json()
        self.assertEqual(seller_notifications["unread_count"], 1)
        placed = seller_notifications["notifications"][0]
        self.assertEqual(placed["notification_type"], "order_placed")
        self.assertIn("2 kg of Mackerel", placed["description"])
        self.assertEqual(placed["reference_id"], order["order_id"])
        self.assertEqual(
            seller.put(
                f"/api/orders/{order['order_id']}/status", json={"order_status": "confirmed"}
            ).status_code,
            200,
        )
        self.assertEqual(
            seller.put(
                f"/api/orders/{order['order_id']}/status", json={"order_status": "completed"}
            ).status_code,
            200,
        )
        customer_notifications = customer.get("/api/notifications").get_json()
        self.assertEqual(customer_notifications["unread_count"], 2)
        self.assertEqual(
            {item["notification_type"] for item in customer_notifications["notifications"]},
            {"order_accepted", "order_completed"},
        )
        self.assertTrue(all(item["reference_id"] == order["order_id"] for item in customer_notifications["notifications"]))

        unrelated_customer = self.app.test_client()
        self.register_and_login(unrelated_customer, "customer")
        self.assertEqual(unrelated_customer.get("/api/notifications").get_json()["unread_count"], 0)
        self.assertEqual(unrelated_customer.patch(f"/api/notifications/{customer_notifications['notifications'][0]['notification_id']}/read").status_code, 404)

    def test_order_chat_notifies_both_customer_and_fisherman(self):
        fisherman = self.app.test_client()
        fisherman_id = self.register_and_login(fisherman, "fisherman")
        fish = fisherman.post(
            "/api/fish", json={"fish_name": "Pomfret", "quantity": 3, "price": 500}
        ).get_json()["fish"]
        customer = self.app.test_client()
        customer_id = self.register_and_login(customer, "customer")
        order = customer.post(
            "/api/orders", json={"items": [{"fish_id": fish["fish_id"], "quantity": 1}]}
        ).get_json()["order"]
        order_id = order["order_id"]

        with patch("routes.messages.translate_text", return_value="Can I collect it at 5?"):
            customer_message = customer.post(
                "/api/messages/translated-text",
                json={
                    "receiver_id": fisherman_id,
                    "order_id": order_id,
                    "message_text": "Can I collect it at 5?",
                    "source_language": "en",
                    "target_language": "kn",
                },
            )
        self.assertEqual(customer_message.status_code, 201, customer_message.get_json())
        self.assertEqual(customer_message.get_json()["message"]["order_id"], order_id)
        fisher_notices = fisherman.get("/api/notifications").get_json()["notifications"]
        order_chat_notice = next(item for item in fisher_notices if item["notification_type"] == "order_text_message")
        self.assertEqual(order_chat_notice["title"], f"Message about order #{order_id}")
        self.assertIn("Test User", order_chat_notice["description"])
        self.assertEqual(order_chat_notice["related_order_id"], order_id)

        fisher_reply = fisherman.post(
            "/api/messages",
            json={"receiver_id": customer_id, "order_id": order_id, "message_text": "Yes, that is fine."},
        )
        self.assertEqual(fisher_reply.status_code, 201, fisher_reply.get_json())
        customer_notices = customer.get("/api/notifications").get_json()["notifications"]
        customer_order_chat = next(item for item in customer_notices if item["notification_type"] == "order_text_message")
        self.assertIn(f"order #{order_id}", customer_order_chat["description"])

        tulu_message = customer.post(
            "/api/messages/audio",
            data={
                "receiver_id": str(fisherman_id),
                "order_id": str(order_id),
                "message_type": "audio",
                "audio": (io.BytesIO(b"\x1a\x45\xdf\xa3Tulu order question"), "order-question.webm"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(tulu_message.status_code, 201, tulu_message.get_json())
        newest_fisher_notices = fisherman.get("/api/notifications").get_json()["notifications"]
        order_voice_notice = next(item for item in newest_fisher_notices if item["notification_type"] == "order_voice_message")
        self.assertIn(f"order #{order_id}", order_voice_notice["description"])

        unrelated = self.app.test_client()
        self.register_and_login(unrelated, "customer")
        invalid_link = unrelated.post(
            "/api/messages",
            json={"receiver_id": fisherman_id, "order_id": order_id, "message_text": "Not my order"},
        )
        self.assertEqual(invalid_link.status_code, 404)

    def test_translated_voice_notification_is_created_after_voice_processing(self):
        sender = self.app.test_client()
        self.register_and_login(sender, "customer")
        recipient = self.app.test_client()
        self.register_and_login(recipient, "fisherman")
        output_directory = self.case_directory / "mock-translated-voice"

        def fake_voice_processing(_audio_path, source_language):
            output_directory.mkdir(exist_ok=True)
            (output_directory / "original.mp3").write_bytes(b"ID3 original audio")
            (output_directory / "translated.wav").write_bytes(b"translated speech")
            (output_directory / "message.json").write_text(
                json.dumps({
                    "original_audio": "original.mp3",
                    "translated_audio": "translated.wav",
                    "original_transcript": "Hello, fresh fish is ready.",
                    "source_language": source_language,
                    "target_language": "kn",
                    "translated_text": "ತಾಜಾ ಮೀನು ಸಿದ್ಧವಾಗಿದೆ.",
                }),
                encoding="utf-8",
            )
            return output_directory

        with patch("routes.messages.process_voice_message", side_effect=fake_voice_processing):
            response = sender.post(
                "/api/messages/translated-audio",
                data={
                    "receiver_id": str(recipient.get("/api/users/profile").get_json()["user"]["user_id"]),
                    "language": "en",
                    "audio": (io.BytesIO(b"ID3 recording input"), "message.mp3"),
                },
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 201, response.get_json())
        saved_message_id = response.get_json()["message"]["message_id"]
        notifications = recipient.get("/api/notifications").get_json()
        self.assertEqual(notifications["unread_count"], 1)
        self.assertEqual(notifications["notifications"][0]["notification_type"], "voice_message")
        self.assertEqual(notifications["notifications"][0]["reference_id"], saved_message_id)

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

