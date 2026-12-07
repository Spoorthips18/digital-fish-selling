"""Small Flask API for the independent Kannada-English module."""

import os
import tempfile
from pathlib import Path

from flask import Blueprint, Flask, jsonify, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

from .fish_voice_entry.voice_entry_from_audio import create_draft
from .translation.translate_text import translate_text
from .voice_messaging.process_voice_message import process_voice_message


MODULE_ROOT = Path(__file__).resolve().parent
ALLOWED_AUDIO_SUFFIXES = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

bp = Blueprint("kannada_english", __name__)


def _audio_upload():
    """Save a validated upload temporarily and return its path and temp folder."""
    uploaded = request.files.get("audio")
    if uploaded is None or not uploaded.filename:
        return None, None, (jsonify(error="Provide an audio file in the 'audio' field."), 400)

    safe_name = secure_filename(uploaded.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_AUDIO_SUFFIXES:
        return None, None, (jsonify(error="Unsupported audio file type."), 400)

    temp_dir = tempfile.TemporaryDirectory(prefix="ke_upload_")
    audio_path = Path(temp_dir.name) / f"recording{suffix}"
    uploaded.save(audio_path)
    return audio_path, temp_dir, None


def _error_response(error: Exception):
    return jsonify(error=str(error)), 400


@bp.get("/api/health")
def health():
    return jsonify(status="ok", module="kannada_english")


@bp.post("/api/translate")
def translate():
    body = request.get_json(silent=True) or {}
    text = body.get("text")
    source_language = body.get("source_language")
    target_language = body.get("target_language")
    if not all(isinstance(value, str) and value.strip() for value in
               (text, source_language, target_language)):
        return jsonify(error="Required: text, source_language, target_language."), 400
    try:
        translated = translate_text(text, source_language, target_language)
        return jsonify(
            original_text=text,
            source_language=source_language,
            target_language=target_language,
            translated_text=translated,
        )
    except Exception as error:
        return _error_response(error)


@bp.post("/api/voice-message")
def voice_message():
    language = request.form.get("language", "")
    audio_path, temp_dir, error_response = _audio_upload()
    if error_response:
        return error_response
    if language not in {"kn", "en"}:
        temp_dir.cleanup()
        return jsonify(error="language must be 'kn' or 'en'."), 400
    try:
        result_dir = process_voice_message(audio_path, language)
        import json

        result = json.loads((result_dir / "message.json").read_text(encoding="utf-8"))
        result["original_audio_url"] = url_for(
            ".voice_message_original_audio", message_id=result_dir.name
        )
        result["translated_audio_url"] = url_for(
            ".voice_message_audio", message_id=result_dir.name
        )
        return jsonify(result), 200
    except Exception as error:
        return _error_response(error)
    finally:
        temp_dir.cleanup()


@bp.get("/api/voice-message/audio/<message_id>")
def voice_message_audio(message_id: str):
    # Restrict access to the generated file within this module's ignored store.
    if not message_id.replace("_", "").isalnum():
        return jsonify(error="Invalid message id."), 400
    audio_dir = MODULE_ROOT / ".voice_messages" / message_id
    if not (audio_dir / "translated_speech.wav").is_file():
        return jsonify(error="Translated audio was not found."), 404
    return send_from_directory(audio_dir, "translated_speech.wav", mimetype="audio/wav")


@bp.get("/api/voice-message/audio/<message_id>/original")
def voice_message_original_audio(message_id: str):
    """Return the preserved recording that the sender originally uploaded."""
    if not message_id.replace("_", "").isalnum():
        return jsonify(error="Invalid message id."), 400
    audio_dir = MODULE_ROOT / ".voice_messages" / message_id
    if not audio_dir.is_dir():
        return jsonify(error="Original audio was not found."), 404
    original_files = list(audio_dir.glob("original.*"))
    if len(original_files) != 1 or not original_files[0].is_file():
        return jsonify(error="Original audio was not found."), 404
    return send_from_directory(audio_dir, original_files[0].name)


@bp.post("/api/fish-listing/draft")
def fish_listing_draft():
    language = request.form.get("language", "")
    audio_path, temp_dir, error_response = _audio_upload()
    if error_response:
        return error_response
    if language not in {"kn", "en"}:
        temp_dir.cleanup()
        return jsonify(error="language must be 'kn' or 'en'."), 400
    try:
        draft = create_draft(audio_path, language)
        return jsonify(draft), 200
    except Exception as error:
        return _error_response(error)
    finally:
        temp_dir.cleanup()


@bp.get("/fish-entry-review")
def fish_entry_review():
    return send_from_directory(MODULE_ROOT / "fish_voice_entry", "review_draft.html")


def create_app() -> Flask:
    """Build a standalone Flask app for local testing."""
    flask_app = Flask(__name__)
    flask_app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    flask_app.register_blueprint(bp)
    return flask_app


app = create_app()


if __name__ == "__main__":
    if not os.environ.get("SARVAM_API_KEY"):
        raise SystemExit("Set SARVAM_API_KEY in this PowerShell session before starting Flask.")
    app.run(host="127.0.0.1", port=5000, debug=False)
