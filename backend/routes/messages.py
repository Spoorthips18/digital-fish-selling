"""Private text and audio message endpoints."""

import sqlite3
import json
import shutil
import tempfile
import uuid
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_from_directory, session
from werkzeug.utils import secure_filename

from database import get_db_connection
from notification_helpers import create_notification
from kannada_English.translation.translate_text import translate_text
from kannada_English.voice_messaging.process_voice_message import process_voice_message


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
    translated_audio_path = message.pop("translated_audio_path", None)
    message["audio_url"] = (
        f"/api/messages/audio/{message['message_id']}" if audio_path else None
    )
    message["translated_audio_url"] = (
        f"/api/messages/audio/{message['message_id']}/translated"
        if translated_audio_path else None
    )
    if message.get("source_language"):
        message["original_transcript"] = message.get("message_text")
    return message


def message_file_path(audio_path):
    """Resolve a generated audio filename only within the configured audio folder."""
    folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"]).resolve()
    candidate = (folder / Path(audio_path).name).resolve()
    if candidate.parent != folder:
        return None
    return candidate


def validate_order_context(connection, raw_order_id, sender_id, receiver_id):
    """Accept an order link only when the sender and receiver are its two parties."""
    if raw_order_id in (None, ""):
        return None, None
    if isinstance(raw_order_id, bool):
        return None, ("order_id must be a positive integer.", 400)
    try:
        order_id = int(raw_order_id)
    except (TypeError, ValueError):
        return None, ("order_id must be a positive integer.", 400)
    if order_id <= 0 or str(order_id) != str(raw_order_id):
        return None, ("order_id must be a positive integer.", 400)
    participant = connection.execute(
        """SELECT 1 FROM orders AS o
           JOIN order_items AS oi ON oi.order_id = o.order_id
           JOIN fish_listings AS fl ON fl.fish_id = oi.fish_id
           WHERE o.order_id = ?
             AND ((o.customer_id = ? AND fl.fisherman_id = ?)
               OR (o.customer_id = ? AND fl.fisherman_id = ?))
           LIMIT 1""",
        (order_id, sender_id, receiver_id, receiver_id, sender_id),
    ).fetchone()
    if participant is None:
        return None, ("That order is not shared by these two accounts.", 404)
    return order_id, None


def add_message_notification(connection, *, sender_id, receiver_id, message_id, is_voice, order_id=None):
    sender = connection.execute(
        "SELECT name FROM users WHERE user_id = ?", (sender_id,)
    ).fetchone()
    sender_name = sender["name"] if sender else "A marketplace user"
    if order_id is not None:
        kind = "order_voice_message" if is_voice else "order_text_message"
        title = f"Voice message about order #{order_id}" if is_voice else f"Message about order #{order_id}"
        description = (
            f"{sender_name} sent you a voice message about order #{order_id}."
            if is_voice else f"{sender_name} sent you a message about order #{order_id}."
        )
    else:
        kind = "voice_message" if is_voice else "text_message"
        title = "New voice message" if is_voice else "New message"
        description = (
            f"{sender_name} sent you a voice message."
            if is_voice else f"You have a new message from {sender_name}."
        )
    create_notification(
        connection,
        recipient_id=receiver_id,
        sender_id=sender_id,
        notification_type=kind,
        title=title,
        description=description,
        reference_type="message",
        reference_id=message_id,
    )


@messages_bp.post("/api/messages")
@login_required
def send_text_message():
    """Store a text message from the signed-in sender to another user."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the message as a JSON object."}), 400

    receiver_id = data.get("receiver_id")
    message_text = data.get("message_text")
    requested_order_id = data.get("order_id")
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
        order_id, order_error = validate_order_context(
            connection, requested_order_id, session["user_id"], receiver_id
        )
        if order_error:
            return jsonify({"error": order_error[0]}), order_error[1]
        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text, order_id)
               VALUES (?, ?, 'text', ?, ?)""",
            (session["user_id"], receiver_id, message_text.strip(), order_id),
        )
        add_message_notification(
            connection, sender_id=session["user_id"], receiver_id=receiver_id,
            message_id=cursor.lastrowid, is_voice=False, order_id=order_id,
        )
        connection.commit()
        message = connection.execute(
            "SELECT * FROM messages WHERE message_id = ?", (cursor.lastrowid,)
        ).fetchone()
        return jsonify({"message": public_message(message)}), 201
    finally:
        connection.close()


@messages_bp.post("/api/messages/translated-text")
@login_required
def send_translated_text_message():
    """Translate and store a typed message with both language versions."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the message as a JSON object."}), 400

    receiver_id = data.get("receiver_id")
    message_text = data.get("message_text")
    source_language = data.get("source_language")
    target_language = data.get("target_language")
    requested_order_id = data.get("order_id")
    if isinstance(receiver_id, bool) or not isinstance(receiver_id, int) or receiver_id <= 0:
        return jsonify({"error": "receiver_id must be a positive integer."}), 400
    if receiver_id == session["user_id"]:
        return jsonify({"error": "You cannot send a message to yourself."}), 400
    if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 5000:
        return jsonify({"error": "message_text must be between 1 and 5000 characters."}), 400
    if source_language not in ("kn", "en") or target_language not in ("kn", "en"):
        return jsonify({"error": "Languages must be 'kn' or 'en'."}), 400
    if source_language == target_language:
        return jsonify({"error": "Source and target languages must be different."}), 400

    connection = get_db_connection()
    try:
        receiver = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (receiver_id,)
        ).fetchone()
        if receiver is None:
            return jsonify({"error": "Recipient account not found."}), 404
        order_id, order_error = validate_order_context(
            connection, requested_order_id, session["user_id"], receiver_id
        )
        if order_error:
            return jsonify({"error": order_error[0]}), order_error[1]

        translated_text = translate_text(message_text.strip(), source_language, target_language)
        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text, order_id)
               VALUES (?, ?, 'text', ?, ?)""",
            (session["user_id"], receiver_id, message_text.strip(), order_id),
        )
        connection.execute(
            """INSERT INTO message_translations
               (message_id, source_language, target_language, translated_text)
               VALUES (?, ?, ?, ?)""",
            (cursor.lastrowid, source_language, target_language, translated_text),
        )
        add_message_notification(
            connection, sender_id=session["user_id"], receiver_id=receiver_id,
            message_id=cursor.lastrowid, is_voice=False, order_id=order_id,
        )
        connection.commit()
        row = connection.execute(
            """SELECT messages.*, message_translations.source_language,
                      message_translations.target_language,
                      message_translations.translated_text,
                      message_translations.translated_audio_path
               FROM messages LEFT JOIN message_translations USING (message_id)
               WHERE messages.message_id = ?""",
            (cursor.lastrowid,),
        ).fetchone()
        return jsonify({"message": public_message(row)}), 201
    except Exception as error:
        connection.rollback()
        return jsonify({"error": str(error)}), 502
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
            """SELECT messages.*, message_translations.source_language,
                      message_translations.target_language,
                      message_translations.translated_text,
                      message_translations.translated_audio_path
               FROM messages
               LEFT JOIN message_translations USING (message_id)
               WHERE (sender_id = ? AND receiver_id = ?)
                  OR (sender_id = ? AND receiver_id = ?)
               ORDER BY created_at, message_id""",
            (session["user_id"], peer_id, peer_id, session["user_id"]),
        ).fetchall()
        messages = [public_message(row) for row in rows]
        return jsonify({"messages": messages, "count": len(messages)})
    finally:
        connection.close()


@messages_bp.get("/api/messages/conversations")
@login_required
def list_conversations():
    """Return the latest message and other account for each conversation."""
    user_id = session["user_id"]
    connection = get_db_connection()
    try:
        rows = connection.execute(
            """WITH conversation_peers AS (
                   SELECT CASE WHEN sender_id = ? THEN receiver_id ELSE sender_id END AS peer_id,
                          MAX(message_id) AS latest_message_id
                   FROM messages
                   WHERE sender_id = ? OR receiver_id = ?
                   GROUP BY peer_id
               )
               SELECT users.user_id AS peer_id, users.name AS peer_name,
                      messages.*, message_translations.source_language,
                      message_translations.target_language,
                      message_translations.translated_text,
                      message_translations.translated_audio_path
               FROM conversation_peers
               JOIN users ON users.user_id = conversation_peers.peer_id
               JOIN messages ON messages.message_id = conversation_peers.latest_message_id
               LEFT JOIN message_translations USING (message_id)
               ORDER BY messages.message_id DESC""",
            (user_id, user_id, user_id),
        ).fetchall()
        conversations = []
        for row in rows:
            conversations.append({
                "peer_id": row["peer_id"],
                "peer_name": row["peer_name"],
                "last_message": public_message(row),
            })
        return jsonify({"conversations": conversations, "count": len(conversations)})
    finally:
        connection.close()


@messages_bp.post("/api/messages/translated-audio")
@login_required
def send_translated_audio_message():
    """Translate a voice message, then store both audio versions in chat history."""
    receiver_value = request.form.get("receiver_id", "")
    try:
        receiver_id = int(receiver_value)
    except ValueError:
        return jsonify({"error": "receiver_id must be a positive integer."}), 400
    if receiver_id <= 0 or receiver_id == session["user_id"]:
        return jsonify({"error": "receiver_id must be another positive account ID."}), 400

    source_language = request.form.get("language", "")
    if source_language not in ("kn", "en"):
        return jsonify({"error": "language must be 'kn' or 'en'."}), 400

    audio = request.files.get("audio")
    if audio is None or not audio.filename:
        return jsonify({"error": "Choose a recording in the 'audio' form field."}), 400
    safe_filename = secure_filename(audio.filename)
    extension = Path(safe_filename).suffix.lower().lstrip(".")
    if extension not in {"mp3", "wav", "m4a", "ogg", "webm"}:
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
        or (extension == "mp3" and (header[:3] == b"ID3" or
            (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0))
        )
    )
    if not valid_signature:
        return jsonify({"error": "The file contents do not match the audio extension."}), 400

    connection = get_db_connection()
    temporary_upload = tempfile.TemporaryDirectory(prefix="translated_voice_")
    message_directory = None
    saved_files = []
    try:
        receiver = connection.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (receiver_id,)
        ).fetchone()
        if receiver is None:
            return jsonify({"error": "Recipient account not found."}), 404
        order_id, order_error = validate_order_context(
            connection, request.form.get("order_id"), session["user_id"], receiver_id
        )
        if order_error:
            return jsonify({"error": order_error[0]}), order_error[1]

        upload_path = Path(temporary_upload.name) / f"recording.{extension}"
        audio.save(upload_path)
        message_directory = process_voice_message(upload_path, source_language)
        metadata = json.loads((message_directory / "message.json").read_text(encoding="utf-8"))
        original_file = message_directory / Path(metadata["original_audio"]).name
        translated_file = message_directory / Path(metadata["translated_audio"]).name
        if not original_file.is_file() or not translated_file.is_file():
            raise RuntimeError("Voice processing did not produce both audio files.")

        audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"])
        audio_folder.mkdir(parents=True, exist_ok=True)
        original_name = f"{uuid.uuid4().hex}.{extension}"
        translated_name = f"{uuid.uuid4().hex}.wav"
        original_destination = audio_folder / original_name
        translated_destination = audio_folder / translated_name
        shutil.copy2(original_file, original_destination)
        saved_files.append(original_destination)
        shutil.copy2(translated_file, translated_destination)
        saved_files.append(translated_destination)

        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text, audio_path, order_id)
               VALUES (?, ?, 'voice', ?, ?, ?)""",
            (session["user_id"], receiver_id, metadata["original_transcript"],
             f"uploads/audio/{original_name}", order_id),
        )
        connection.execute(
            """INSERT INTO message_translations
               (message_id, source_language, target_language, translated_text, translated_audio_path)
               VALUES (?, ?, ?, ?, ?)""",
            (cursor.lastrowid, metadata["source_language"], metadata["target_language"],
             metadata["translated_text"], f"uploads/audio/{translated_name}"),
        )
        add_message_notification(
            connection, sender_id=session["user_id"], receiver_id=receiver_id,
            message_id=cursor.lastrowid, is_voice=True, order_id=order_id,
        )
        connection.commit()
        row = connection.execute(
            """SELECT messages.*, message_translations.source_language,
                      message_translations.target_language,
                      message_translations.translated_text,
                      message_translations.translated_audio_path
               FROM messages LEFT JOIN message_translations USING (message_id)
               WHERE messages.message_id = ?""",
            (cursor.lastrowid,),
        ).fetchone()
        return jsonify({"message": public_message(row)}), 201
    except Exception as error:
        connection.rollback()
        for saved_file in saved_files:
            saved_file.unlink(missing_ok=True)
        return jsonify({"error": str(error)}), 502
    finally:
        connection.close()
        temporary_upload.cleanup()
        if message_directory is not None:
            shutil.rmtree(message_directory, ignore_errors=True)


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
        order_id, order_error = validate_order_context(
            connection, request.form.get("order_id"), session["user_id"], receiver_id
        )
        if order_error:
            return jsonify({"error": order_error[0]}), order_error[1]

        audio_folder = Path(current_app.config["AUDIO_UPLOAD_FOLDER"])
        audio_folder.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.{extension}"
        saved_file = audio_folder / filename
        audio.save(saved_file)
        relative_path = f"uploads/audio/{filename}"

        cursor = connection.execute(
            """INSERT INTO messages (sender_id, receiver_id, message_type, message_text, audio_path, order_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session["user_id"], receiver_id, message_type, message_text, relative_path, order_id),
        )
        add_message_notification(
            connection, sender_id=session["user_id"], receiver_id=receiver_id,
            message_id=cursor.lastrowid, is_voice=True, order_id=order_id,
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


@messages_bp.get("/api/messages/audio/<int:message_id>/translated")
@login_required
def get_translated_audio_message(message_id):
    """Allow only the sender or receiver to retrieve translated speech."""
    connection = get_db_connection()
    try:
        message = connection.execute(
            """SELECT messages.sender_id, messages.receiver_id,
                      message_translations.translated_audio_path
               FROM messages JOIN message_translations USING (message_id)
               WHERE messages.message_id = ?""",
            (message_id,),
        ).fetchone()
    finally:
        connection.close()

    if message is None or session["user_id"] not in (message["sender_id"], message["receiver_id"]):
        return jsonify({"error": "Audio message not found."}), 404
    if not message["translated_audio_path"]:
        return jsonify({"error": "Translated audio was not found."}), 404

    audio_file = message_file_path(message["translated_audio_path"])
    if audio_file is None or not audio_file.is_file():
        return jsonify({"error": "Translated audio file was not found."}), 404
    response = send_from_directory(
        current_app.config["AUDIO_UPLOAD_FOLDER"], audio_file.name, as_attachment=False,
        mimetype="audio/wav",
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response
