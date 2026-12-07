"""Private text and audio message endpoints."""

import sqlite3
import uuid
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_from_directory, session

from database import get_db_connection


messages_bp = Blueprint("messages", __name__)


def login_required(view_function):
    """Require a valid signed-in account for a messaging operation."""
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return jsonify({"error": "Please log in first."}), 401
        connection = get_db_connection()
        try:
            user = connection.execute(
                "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        finally:
            connection.close()
        if user is None:
            session.clear()
            return jsonify({"error": "Account not found. Please log in again."}), 401
        return view_function(*args, **kwargs)
    return wrapped_view


def public_message(row):
    """Hide the filesystem path and expose a retrieval URL instead."""
    message = dict(row)
    audio_path = message.pop("audio_path")
    message["audio_url"] = (
        f"/api/messages/audio/{message['message_id']}" if audio_path else None
    )
    return message


def message_file_path(audio_path):
    """Resolve a generated audio filename only within the configured audio folder."""
    folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"]).resolve()
    candidate = (folder / Path(audio_path).name).resolve()
    if candidate.parent != folder:
        return None
    return candidate


@messages_bp.post("/api/messages")
@login_required
def send_text_message():
    """Store a text message from the signed-in sender to another user."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the message as a JSON object."}), 400

    receiver_id = data.get("receiver_id")
    message_text = data.get("message_text")
    message_type = data.get("message_type", "text")
    if isinstance(receiver_id, bool) or not isinstance(receiver_id, int) or receiver_id <= 0:
        return jsonify({"error": "receiver_id must be a positive integer."}), 400
    if receiver_id == session["user_id"]:
        return jsonify({"error": "You cannot send a message to yourself."}), 400
    if message_type != "text":
        return jsonify({"error": "Use the audio endpoint for audio or voice messages."}), 400
    if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 5000:
        return jsonify({"error": "message_text must be between 1 and 5000 characters."}), 400

    connection = get_db_connection()
    try:
        receiver = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (receiver_id,)
        ).fetchone()
        if receiver is None:
            return jsonify({"error": "Recipient account not found."}), 404
        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text)
               VALUES (?, ?, 'text', ?)""",
            (session["user_id"], receiver_id, message_text.strip()),
        )
        connection.commit()
        message = connection.execute(
            "SELECT * FROM messages WHERE message_id = ?", (cursor.lastrowid,)
        ).fetchone()
        return jsonify({"message": public_message(message)}), 201
    finally:
        connection.close()


@messages_bp.get("/api/messages")
@login_required
def get_conversation():
    """Return messages exchanged with the requested user, oldest first."""
    raw_peer_id = request.args.get("with_user")
    try:
        peer_id = int(raw_peer_id)
    except (TypeError, ValueError):
        return jsonify({"error": "Provide a positive with_user account ID."}), 400
    if peer_id <= 0 or peer_id == session["user_id"]:
        return jsonify({"error": "with_user must be another positive account ID."}), 400

    connection = get_db_connection()
    try:
        peer = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (peer_id,)
        ).fetchone()
        if peer is None:
            return jsonify({"error": "Conversation user not found."}), 404
        rows = connection.execute(
            """SELECT * FROM messages
               WHERE (sender_id = ? AND receiver_id = ?)
                  OR (sender_id = ? AND receiver_id = ?)
               ORDER BY created_at, message_id""",
            (session["user_id"], peer_id, peer_id, session["user_id"]),
        ).fetchall()
        messages = [public_message(row) for row in rows]
        return jsonify({"messages": messages, "count": len(messages)})
    finally:
        connection.close()


@messages_bp.post("/api/messages/audio")
@login_required
def send_audio_message():
    """Store an audio recording without translating or transcribing it."""
    receiver_value = request.form.get("receiver_id", "")
    try:
        receiver_id = int(receiver_value)
    except ValueError:
        return jsonify({"error": "receiver_id must be a positive integer."}), 400
    if receiver_id <= 0 or receiver_id == session["user_id"]:
        return jsonify({"error": "receiver_id must be another positive account ID."}), 400

    message_type = request.form.get("message_type", "audio")
    if message_type not in ("audio", "voice"):
        return jsonify({"error": "message_type must be 'audio' or 'voice'."}), 400
    message_text = request.form.get("message_text")
    if message_text is not None:
        message_text = message_text.strip()
        if len(message_text) > 5000:
            return jsonify({"error": "message_text must be 5000 characters or fewer."}), 400
        message_text = message_text or None

    audio = request.files.get("audio")
    if audio is None or not audio.filename:
        return jsonify({"error": "Choose a recording in the 'audio' form field."}), 400
    extension = audio.filename.rsplit(".", 1)[-1].lower() if "." in audio.filename else ""
    supported = {"mp3", "wav", "m4a", "ogg", "webm"}
    if extension not in supported:
        return jsonify({"error": "Allowed audio types are MP3, WAV, M4A, OGG, and WebM."}), 400

    audio.stream.seek(0, 2)
    size = audio.stream.tell()
    audio.stream.seek(0)
    if size == 0:
        return jsonify({"error": "The audio file is empty."}), 400
    if size > current_app.config["MAX_AUDIO_SIZE"]:
        return jsonify({"error": "Audio recordings must be 10 MiB or smaller."}), 413

    header = audio.stream.read(12)
    audio.stream.seek(0)
    valid_signature = (
        (extension == "wav" and header[:4] == b"RIFF" and header[8:12] == b"WAVE")
        or (extension == "ogg" and header[:4] == b"OggS")
        or (extension == "webm" and header[:4] == b"\x1a\x45\xdf\xa3")
        or (extension == "m4a" and header[4:8] == b"ftyp")
        or (
            extension == "mp3"
            and (header[:3] == b"ID3" or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0))
        )
    )
    if not valid_signature:
        return jsonify({"error": "The file contents do not match the audio extension."}), 400

    connection = get_db_connection()
    saved_file = None
    try:
        receiver = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (receiver_id,)
        ).fetchone()
        if receiver is None:
            return jsonify({"error": "Recipient account not found."}), 404

        audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"])
        audio_folder.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.{extension}"
        saved_file = audio_folder / filename
        audio.save(saved_file)
        relative_path = f"uploads/audio/{filename}"

        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text, audio_path)
               VALUES (?, ?, ?, ?, ?)""",
            (session["user_id"], receiver_id, message_type, message_text, relative_path),
        )
        connection.commit()
        message = connection.execute(
            "SELECT * FROM messages WHERE message_id = ?", (cursor.lastrowid,)
        ).fetchone()
        return jsonify({"message": public_message(message)}), 201
    except sqlite3.IntegrityError:
        connection.rollback()
        if saved_file is not None:
            saved_file.unlink(missing_ok=True)
        return jsonify({"error": "The message could not be saved."}), 400
    except Exception:
        connection.rollback()
        if saved_file is not None:
            saved_file.unlink(missing_ok=True)
        raise
    finally:
        connection.close()


@messages_bp.get("/api/messages/audio/<int:message_id>")
@login_required
def get_audio_message(message_id):
    """Allow only the sender or receiver to retrieve the original recording."""
    connection = get_db_connection()
    try:
        message = connection.execute(
            "SELECT sender_id, receiver_id, audio_path FROM messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
    finally:
        connection.close()

    if message is None or session["user_id"] not in (message["sender_id"], message["receiver_id"]):
        return jsonify({"error": "Audio message not found."}), 404
    if not message["audio_path"]:
        return jsonify({"error": "Audio message not found."}), 404

    audio_file = message_file_path(message["audio_path"])
    if audio_file is None or not audio_file.is_file():
        return jsonify({"error": "Audio file not found."}), 404
    response = send_from_directory(
        current_app.config["AUDIO_UPLOAD_FOLDER"], audio_file.name, as_attachment=False
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response
