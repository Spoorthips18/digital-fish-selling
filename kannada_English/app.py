"""Small Flask API for the independent Kannada-English module."""

import os
import tempfile
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

from fish_voice_entry.voice_entry_from_audio import create_draft
from translation.translate_text import translate_text
from voice_messaging.process_voice_message import process_voice_message


MODULE_ROOT = Path(__file__).resolve().parent
ALLOWED_AUDIO_SUFFIXES = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES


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


@app.get("/api/health")
def health():
    return jsonify(status="ok", module="kannada_english")


@app.post("/api/translate")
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


@app.post("/api/voice-message")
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
        result["translated_audio_url"] = f"/api/voice-message/audio/{result_dir.name}"
        return jsonify(result), 200
    except Exception as error:
        return _error_response(error)
    finally:
        temp_dir.cleanup()


@app.get("/api/voice-message/audio/<message_id>")
def voice_message_audio(message_id: str):
    # Restrict access to the generated file within this module's ignored store.
    if not message_id.isalnum() and "_" not in message_id:
        return jsonify(error="Invalid message id."), 400
    audio_dir = MODULE_ROOT / ".voice_messages" / message_id
    if not (audio_dir / "translated_speech.wav").is_file():
        return jsonify(error="Translated audio was not found."), 404
    return send_from_directory(audio_dir, "translated_speech.wav", mimetype="audio/wav")


@app.post("/api/fish-listing/draft")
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


@app.get("/fish-entry-review")
def fish_entry_review():
    return send_from_directory(MODULE_ROOT / "fish_voice_entry", "review_draft.html")


if __name__ == "__main__":
    if not os.environ.get("SARVAM_API_KEY"):
        raise SystemExit("Set SARVAM_API_KEY in this PowerShell session before starting Flask.")
    app.run(host="127.0.0.1", port=5000, debug=False)
