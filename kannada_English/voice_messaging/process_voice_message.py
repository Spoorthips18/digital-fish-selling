"""Create translated speech artifacts from a short recorded voice message."""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from sarvamai import SarvamAI
from sarvamai.play import save


LANGUAGES = {
    "kn": {"code": "kn-IN", "other": "en"},
    "en": {"code": "en-IN", "other": "kn"},
}
MODULE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_ROOT = MODULE_ROOT / ".voice_messages"


def process_voice_message(audio_path: Path, source_language: str) -> Path:
    """Save the original recording, transcript, translation and translated WAV."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set in this PowerShell session.")
    if source_language not in LANGUAGES:
        raise ValueError("Source language must be 'kn' (Kannada) or 'en' (English).")
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    client = SarvamAI(api_subscription_key=api_key)
    source = LANGUAGES[source_language]
    target_language = source["other"]
    target = LANGUAGES[target_language]

    with audio_path.open("rb") as audio:
        transcription = client.speech_to_text.transcribe(
            file=audio,
            model="saaras:v4",
            mode="transcribe",
            language_code=source["code"],
        )
    original_transcript = transcription.transcript.strip()
    if not original_transcript:
        raise RuntimeError("No speech was recognized; no message artifacts were saved.")

    translation = client.text.translate(
        input=original_transcript,
        source_language_code=source["code"],
        target_language_code=target["code"],
        model="mayura:v1",
        mode="formal",
    )
    translated_text = translation.translated_text.strip()

    speech = client.text_to_speech.convert(
        text=translated_text,
        language_code=target["code"],
        model="bulbul:v4-flash",
        speaker="shubh_enhi_ads",
    )

    message_dir = DEFAULT_OUTPUT_ROOT / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    message_dir.mkdir(parents=True, exist_ok=False)
    saved_original = message_dir / f"original{audio_path.suffix or '.audio'}"
    shutil.copy2(audio_path, saved_original)
    save(speech, str(message_dir / "translated_speech.wav"))

    metadata = {
        "source_language": source_language,
        "target_language": target_language,
        "original_audio": saved_original.name,
        "original_transcript": original_transcript,
        "translated_text": translated_text,
        "translated_audio": "translated_speech.wav",
    }
    (message_dir / "message.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return message_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe, translate and generate translated speech for an audio "
            "recording shorter than 30 seconds."
        )
    )
    parser.add_argument("audio_file", help="Path to the original audio recording")
    parser.add_argument("--language", required=True, choices=("kn", "en"))
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        output_dir = process_voice_message(
            Path(args.audio_file).expanduser().resolve(), args.language
        )
        print(f"Voice message files saved in: {output_dir}")
        print("Review message.json for the original transcript and translated text.")
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
