"""Transcribe a short Kannada or English audio file with Sarvam Saaras."""

import argparse
import os
import sys
from pathlib import Path

from sarvamai import SarvamAI


LANGUAGE_CODES = {"kn": "kn-IN", "en": "en-IN"}


def transcribe_audio(audio_file: Path, language: str) -> str:
    """Return the transcript for an audio file shorter than 30 seconds."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set in this PowerShell session.")
    if language not in LANGUAGE_CODES:
        raise ValueError("Language must be 'kn' (Kannada) or 'en' (English).")
    if not audio_file.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_file}")

    client = SarvamAI(api_subscription_key=api_key)
    with audio_file.open("rb") as audio:
        response = client.speech_to_text.transcribe(
            file=audio,
            model="saaras:v4",
            mode="transcribe",
            language_code=LANGUAGE_CODES[language],
        )
    return response.transcript.strip()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe a short Kannada or English audio file with Sarvam."
    )
    parser.add_argument("audio_file", help="Path to a recording, such as a .webm file")
    parser.add_argument("--language", required=True, choices=("kn", "en"))
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        transcript = transcribe_audio(Path(args.audio_file).expanduser().resolve(), args.language)
        print("Transcript:")
        print(transcript if transcript else "(No speech was recognized.)")
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
