"""Fish listing endpoints."""

import math
import sqlite3
import uuid
from datetime import date, time as parsed_time
from pathlib import Path
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, send_from_directory, session

from database import get_db_connection


fish_bp = Blueprint("fish", __name__)
FISH_FIELDS = (
    "fish_id, fisherman_id, fish_name, description, quantity, price, image_path, voice_only, voice_audio_path, catch_period, pickup_location, "
    "catch_date, availability_date, availability_time, status, created_at"
)
MARKETPLACE_FIELDS = (
    "fl.fish_id, fl.fisherman_id, fl.fish_name, fl.description, fl.quantity, fl.price, "
    "fl.image_path, fl.voice_only, fl.voice_audio_path, fl.catch_period, fl.pickup_location, fl.catch_date, fl.availability_date, "
    "fl.availability_time, fl.status, fl.created_at, u.name AS fisherman_name"
)
ALLOWED_STATUSES = {"available", "reserved", "sold", "unavailable"}
OPTIONAL_TEXT_FIELDS = {
    "description": 2000,
    "catch_period": 20,
    "pickup_location": 200,
    "catch_date": 10,
    "availability_date": 10,
    "availability_time": 20,
}


def fisherman_required(view_function):
    """Require a logged-in user whose account role is fisherman."""
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return jsonify({"error": "Please log in first."}), 401

        connection = get_db_connection()
        try:
            user = connection.execute(
                "SELECT role FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        finally:
            connection.close()

        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        if user["role"] != "fisherman":
            return jsonify({"error": "A fisherman account is required for this action."}), 403
        return view_function(*args, **kwargs)

    return wrapped_view


def read_json_object():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def validated_listing(data, existing=None):
    """Validate new or changed listing fields; return data and an error."""
    existing = existing or {}
    values = {}

    fish_name = data.get("fish_name", existing.get("fish_name"))
    if not isinstance(fish_name, str) or not fish_name.strip() or len(fish_name.strip()) > 100:
        return None, "fish_name must be between 1 and 100 characters."
    values["fish_name"] = fish_name.strip()

    for field in OPTIONAL_TEXT_FIELDS:
        value = data.get(field, existing.get(field))
        if value is not None and not isinstance(value, str):
            return None, f"{field} must be text or null."
        max_length = OPTIONAL_TEXT_FIELDS[field]
        if value is not None and len(value) > max_length:
            return None, f"{field} must be {max_length} characters or fewer."
        values[field] = value.strip() if isinstance(value, str) else None

    if values["catch_period"] not in (None, "", "morning", "afternoon", "evening"):
        return None, "catch_period must be morning, afternoon, evening, or null."
    if values["catch_period"] == "":
        values["catch_period"] = None

    for field in ("catch_date", "availability_date"):
        value = values[field]
        if value is not None:
            try:
                parsed_date = date.fromisoformat(value)
            except ValueError:
                return None, f"{field} must use YYYY-MM-DD format."
            if parsed_date.isoformat() != value:
                return None, f"{field} must use YYYY-MM-DD format."

    if values["availability_time"] is not None:
        try:
            parsed_time.fromisoformat(values["availability_time"])
        except ValueError:
            return None, "availability_time must use HH:MM or HH:MM:SS format."
    for field, minimum in (("quantity", 0), ("price", 0)):
        value = data.get(field, existing.get(field))
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None, f"{field} must be a valid number."
        if (field == "quantity" and value <= minimum) or (field == "price" and value < minimum):
            return None, "quantity must be greater than zero and price cannot be negative."
        values[field] = float(value)

    status = data.get("status", existing.get("status", "available"))
    if not isinstance(status, str) or status not in ALLOWED_STATUSES:
        return None, "status must be available, reserved, sold, or unavailable."
    values["status"] = status
    return values, None


def get_listing(connection, fish_id):
    return connection.execute(
        f"SELECT {FISH_FIELDS} FROM fish_listings WHERE fish_id = ?", (fish_id,)
    ).fetchone()


def public_listing(row):
    """Return listing fields and an audio URL without exposing a disk path."""
    listing = dict(row)
    audio_path = listing.pop("voice_audio_path", None)
    listing["voice_audio_url"] = (
        f"/api/fish/{listing['fish_id']}/voice-audio" if audio_path else None
    )
    return listing


@fish_bp.post("/api/fish")
@fisherman_required
def create_fish_listing():
    """Create a listing owned by the signed-in fisherman."""
    data = read_json_object()
    if data is None:
        return jsonify({"error": "Send the listing as a JSON object."}), 400
    values, error = validated_listing(data)
    if error:
        return jsonify({"error": error}), 400

    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """INSERT INTO fish_listings
               (fisherman_id, fish_name, description, quantity, price, catch_period, pickup_location,
                catch_date, availability_date, availability_time, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session["user_id"], values["fish_name"], values["description"],
                values["quantity"], values["price"], values["catch_period"], values["pickup_location"], values["catch_date"],
                values["availability_date"], values["availability_time"], values["status"],
            ),
        )
        connection.commit()
        listing = get_listing(connection, cursor.lastrowid)
        return jsonify({"fish": public_listing(listing)}), 201
    finally:
        connection.close()


@fish_bp.post("/api/fish/voice-only")
@fisherman_required
def create_tulu_voice_listing():
    """Publish a Tulu catch listing using only its original audio recording."""
    audio = request.files.get("audio")
    if audio is None or not audio.filename:
        return jsonify({"error": "Choose the Tulu recording in the 'audio' field."}), 400
    extension = audio.filename.rsplit(".", 1)[-1].lower() if "." in audio.filename else ""
    if extension not in {"mp3", "wav", "m4a", "ogg", "webm"}:
        return jsonify({"error": "Allowed audio types are MP3, WAV, M4A, OGG, and WebM."}), 400

    audio.stream.seek(0, 2)
    size = audio.stream.tell()
    audio.stream.seek(0)
    if size == 0:
        return jsonify({"error": "The recording is empty."}), 400
    if size > current_app.config["MAX_AUDIO_SIZE"]:
        return jsonify({"error": "Audio recordings must be 10 MiB or smaller."}), 413
    header = audio.stream.read(12)
    audio.stream.seek(0)
    valid_signature = (
        (extension == "wav" and header[:4] == b"RIFF" and header[8:12] == b"WAVE")
        or (extension == "ogg" and header[:4] == b"OggS")
        or (extension == "webm" and header[:4] == b"\x1a\x45\xdf\xa3")
        or (extension == "m4a" and header[4:8] == b"ftyp")
        or (extension == "mp3" and (header[:3] == b"ID3" or
            (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0))
        )
    )
    if not valid_signature:
        return jsonify({"error": "The file contents do not match the audio extension."}), 400

    audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"])
    audio_folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{extension}"
    saved_file = audio_folder / filename
    audio.save(saved_file)
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """INSERT INTO fish_listings
               (fisherman_id, fish_name, description, quantity, price,
                voice_only, voice_audio_path, status)
               VALUES (?, 'Tulu voice catch', 'Tulu voice-only catch listing', 0, 0, 1, ?, 'available')""",
            (session["user_id"], f"uploads/audio/{filename}"),
        )
        connection.commit()
        listing = get_listing(connection, cursor.lastrowid)
        return jsonify({"fish": public_listing(listing)}), 201
    except sqlite3.IntegrityError:
        connection.rollback()
        saved_file.unlink(missing_ok=True)
        return jsonify({"error": "The Tulu voice listing could not be saved."}), 400
    except Exception:
        connection.rollback()
        saved_file.unlink(missing_ok=True)
        raise
    finally:
        connection.close()


@fish_bp.get("/api/fish")
def list_fish():
    """List available fish publicly, or a fisherman's own listings with mine=true."""
    mine = request.args.get("mine", "").lower() in ("1", "true")
    connection = get_db_connection()
    try:
        if mine:
            user_id = session.get("user_id")
            if user_id is None:
                return jsonify({"error": "Please log in first to view your listings."}), 401
            user = connection.execute(
                "SELECT role FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if user is None:
                session.clear()
                return jsonify({"error": "Account not found. Please log in again."}), 401
            if user["role"] != "fisherman":
                return jsonify({"error": "A fisherman account is required for this view."}), 403
            listings = connection.execute(
                f"SELECT {MARKETPLACE_FIELDS} FROM fish_listings AS fl "
                "JOIN users AS u ON u.user_id = fl.fisherman_id "
                "WHERE fl.fisherman_id = ? ORDER BY fl.created_at DESC, fl.fish_id DESC",
                (user_id,),
            ).fetchall()
        else:
            listings = connection.execute(
                f"SELECT {MARKETPLACE_FIELDS} FROM fish_listings AS fl "
                "JOIN users AS u ON u.user_id = fl.fisherman_id "
                "WHERE fl.status = 'available' ORDER BY fl.created_at DESC, fl.fish_id DESC"
            ).fetchall()
        return jsonify({"fish": [public_listing(listing) for listing in listings], "count": len(listings)})
    finally:
        connection.close()


@fish_bp.get("/api/fish/<int:fish_id>")
def get_fish_listing(fish_id):
    """Show an available listing, or any listing to its owner."""
    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
        if listing is None:
            return jsonify({"error": "Fish listing not found."}), 404
        is_owner = session.get("user_id") == listing["fisherman_id"]
        if listing["status"] != "available" and not is_owner:
            return jsonify({"error": "Fish listing not found."}), 404
        return jsonify({"fish": public_listing(listing)})
    finally:
        connection.close()


@fish_bp.put("/api/fish/<int:fish_id>")
@fisherman_required
def update_fish_listing(fish_id):
    """Update a listing only when it belongs to the signed-in fisherman."""
    data = read_json_object()
    if data is None:
        return jsonify({"error": "Send the changed fields as a JSON object."}), 400

    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
        if listing is None or listing["fisherman_id"] != session["user_id"]:
            return jsonify({"error": "Fish listing not found."}), 404

        values, error = validated_listing(data, dict(listing))
        if error:
            return jsonify({"error": error}), 400
        connection.execute(
            """UPDATE fish_listings
               SET fish_name = ?, description = ?, quantity = ?, price = ?,
                   catch_period = ?, pickup_location = ?, catch_date = ?, availability_date = ?, availability_time = ?, status = ?
               WHERE fish_id = ? AND fisherman_id = ?""",
            (
                values["fish_name"], values["description"], values["quantity"],
                values["price"], values["catch_period"], values["pickup_location"], values["catch_date"], values["availability_date"],
                values["availability_time"], values["status"], fish_id, session["user_id"],
            ),
        )
        connection.commit()
        updated = get_listing(connection, fish_id)
        return jsonify({"fish": public_listing(updated)})
    finally:
        connection.close()


@fish_bp.delete("/api/fish/<int:fish_id>")
@fisherman_required
def delete_fish_listing(fish_id):
    """Delete an owned listing that is not referenced by an order."""
    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
        if listing is None or listing["fisherman_id"] != session["user_id"]:
            return jsonify({"error": "Fish listing not found."}), 404
        try:
            connection.execute(
                "DELETE FROM fish_listings WHERE fish_id = ? AND fisherman_id = ?",
                (fish_id, session["user_id"]),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            connection.rollback()
            return jsonify({"error": "This listing is part of an order and cannot be deleted."}), 409
        remove_stored_image(listing["image_path"])
        remove_stored_audio(listing["voice_audio_path"])
        return jsonify({"message": "Fish listing deleted."})
    finally:
        connection.close()



def remove_stored_image(image_path):
    """Remove a generated upload file without following paths outside the upload folder."""
    if not image_path:
        return
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    image_file = (upload_folder / Path(image_path).name).resolve()
    if image_file.parent == upload_folder and image_file.is_file():
        image_file.unlink()


def remove_stored_audio(audio_path):
    """Remove a generated listing recording without following external paths."""
    if not audio_path:
        return
    audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"]).resolve()
    audio_file = (audio_folder / Path(audio_path).name).resolve()
    if audio_file.parent == audio_folder and audio_file.is_file():
        audio_file.unlink()


@fish_bp.get("/api/fish/<int:fish_id>/voice-audio")
def get_fish_voice_audio(fish_id):
    """Play a published Tulu voice listing or the owner's own recording."""
    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
    finally:
        connection.close()
    if listing is None or not listing["voice_only"] or not listing["voice_audio_path"]:
        return jsonify({"error": "Voice listing not found."}), 404
    if listing["status"] != "available" and session.get("user_id") != listing["fisherman_id"]:
        return jsonify({"error": "Voice listing not found."}), 404
    audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"]).resolve()
    audio_file = (audio_folder / Path(listing["voice_audio_path"]).name).resolve()
    if audio_file.parent != audio_folder or not audio_file.is_file():
        return jsonify({"error": "The voice recording could not be found."}), 404
    response = send_from_directory(audio_folder, audio_file.name, as_attachment=False)
    response.headers["Cache-Control"] = "public, max-age=300" if listing["status"] == "available" else "private, no-store"
    return response


@fish_bp.post("/api/fish/<int:fish_id>/image")
@fisherman_required
def upload_fish_image(fish_id):
    """Upload or replace the photo for a listing owned by the signed-in fisherman."""
    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
        if listing is None or listing["fisherman_id"] != session["user_id"]:
            return jsonify({"error": "Fish listing not found."}), 404

        image = request.files.get("image")
        if image is None or not image.filename:
            return jsonify({"error": "Choose an image file in the 'image' form field."}), 400

        extension = image.filename.rsplit(".", 1)[-1].lower() if "." in image.filename else ""
        allowed_extensions = {"jpg", "jpeg", "png", "webp"}
        if extension not in allowed_extensions:
            return jsonify({"error": "Allowed photo types are JPG, PNG, and WebP."}), 400

        image.stream.seek(0, 2)
        size = image.stream.tell()
        image.stream.seek(0)
        if size == 0:
            return jsonify({"error": "The image file is empty."}), 400
        if size > current_app.config["MAX_PHOTO_SIZE"]:
            return jsonify({"error": "Fish photos must be 5 MiB or smaller."}), 413

        header = image.stream.read(12)
        image.stream.seek(0)
        is_jpeg = extension in ("jpg", "jpeg") and header.startswith(b"\xff\xd8\xff")
        is_png = extension == "png" and header.startswith(b"\x89PNG\r\n\x1a\n")
        is_webp = extension == "webp" and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
        if not (is_jpeg or is_png or is_webp):
            return jsonify({"error": "The file contents do not match the image extension."}), 400

        upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
        upload_folder.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.{extension}"
        image_file = upload_folder / filename
        image.save(image_file)
        relative_path = f"uploads/fish/{filename}"

        try:
            connection.execute(
                "UPDATE fish_listings SET image_path = ? WHERE fish_id = ? AND fisherman_id = ?",
                (relative_path, fish_id, session["user_id"]),
            )
            connection.commit()
        except Exception:
            image_file.unlink(missing_ok=True)
            raise

        remove_stored_image(listing["image_path"])
        return jsonify({
            "message": "Fish photo uploaded.",
            "image_url": f"/api/fish/{fish_id}/image",
        })
    finally:
        connection.close()


@fish_bp.get("/api/fish/<int:fish_id>/image")
def get_fish_image(fish_id):
    """Serve a public available listing photo or one an order participant may view."""
    connection = get_db_connection()
    try:
        listing = get_listing(connection, fish_id)
        if listing is not None:
            is_owner = session.get("user_id") == listing["fisherman_id"]
            is_buyer = False
            if session.get("user_id") is not None and not is_owner:
                is_buyer = connection.execute(
                    """SELECT 1 FROM order_items AS oi
                       JOIN orders AS o ON o.order_id = oi.order_id
                       WHERE oi.fish_id = ? AND o.customer_id = ? LIMIT 1""",
                    (fish_id, session["user_id"]),
                ).fetchone() is not None
    finally:
        connection.close()

    if listing is None:
        return jsonify({"error": "Fish listing not found."}), 404
    if listing["status"] != "available" and not (is_owner or is_buyer):
        return jsonify({"error": "Fish listing not found."}), 404
    if not listing["image_path"]:
        return jsonify({"error": "This listing has no photo."}), 404

    filename = Path(listing["image_path"]).name
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"], filename, as_attachment=False
    )



@fish_bp.get("/api/fish/search")
def search_fish():
    """Search available fish by name, price range, and availability date/time."""
    query = request.args.get("q", "").strip()
    if len(query) > 100:
        return jsonify({"error": "Search text must be 100 characters or fewer."}), 400

    filters = ["status = ?"]
    parameters = ["available"]
    if query:
        filters.append("LOWER(fish_name) LIKE LOWER(?)")
        parameters.append(f"%{query}%")

    price_values = {}
    for field in ("min_price", "max_price"):
        raw_value = request.args.get(field)
        if raw_value is None:
            continue
        try:
            value = float(raw_value)
        except ValueError:
            return jsonify({"error": f"{field} must be a valid number."}), 400
        if not math.isfinite(value) or value < 0:
            return jsonify({"error": f"{field} must be a non-negative number."}), 400
        price_values[field] = value
        operator = ">=" if field == "min_price" else "<="
        filters.append(f"price {operator} ?")
        parameters.append(value)

    if price_values.get("min_price", 0) > price_values.get("max_price", math.inf):
        return jsonify({"error": "min_price cannot be greater than max_price."}), 400

    availability_date = request.args.get("availability_date")
    if availability_date:
        try:
            parsed_date = date.fromisoformat(availability_date)
        except ValueError:
            return jsonify({"error": "availability_date must use YYYY-MM-DD format."}), 400
        if parsed_date.isoformat() != availability_date:
            return jsonify({"error": "availability_date must use YYYY-MM-DD format."}), 400
        filters.append("availability_date = ?")
        parameters.append(availability_date)

    availability_time = request.args.get("availability_time")
    if availability_time:
        try:
            parsed_time.fromisoformat(availability_time)
        except ValueError:
            return jsonify({"error": "availability_time must use HH:MM or HH:MM:SS format."}), 400
        filters.append("availability_time = ?")
        parameters.append(availability_time)

    connection = get_db_connection()
    try:
        listings = connection.execute(
            f"SELECT {FISH_FIELDS} FROM fish_listings WHERE {' AND '.join(filters)} "
            "ORDER BY created_at DESC, fish_id DESC",
            parameters,
        ).fetchall()
        return jsonify({"fish": [public_listing(listing) for listing in listings], "count": len(listings)})
    finally:
        connection.close()
