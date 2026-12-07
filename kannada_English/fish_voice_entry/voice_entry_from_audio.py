"""Transcribe a short recording and create a review-only fish listing draft."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from sarvamai import SarvamAI

try:
    from .extract_listing import extract_listing
except ImportError:  # Also allow running this file directly from PowerShell.
    from extract_listing import extract_listing


LANGUAGE_CODES = {"kn": "kn-IN", "en": "en-IN"}


def create_draft(audio_path: Path, language: str) -> dict[str, Any]:
    """Transcribe the audio, then extract stated listing details."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set in this PowerShell session.")
    if language not in LANGUAGE_CODES:
        raise ValueError("Language must be 'kn' (Kannada) or 'en' (English).")
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    client = SarvamAI(api_subscription_key=api_key)
    with audio_path.open("rb") as audio:
        transcription = client.speech_to_text.transcribe(
            file=audio,
            model="saaras:v4",
            mode="transcribe",
            language_code=LANGUAGE_CODES[language],
        )

    transcript = transcription.transcript.strip()
    draft = extract_listing(transcript)
    draft["transcript"] = transcript
    draft["source_audio_filename"] = audio_path.name
    return draft


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe an audio clip under 30 seconds and extract a review-only "
            "fish listing draft."
        )
    )
    parser.add_argument("audio_file", help="Path to a short audio recording")
    parser.add_argument("--language", required=True, choices=("kn", "en"))
    parser.add_argument("--output", default="fish-listing-draft.json")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        draft = create_draft(Path(args.audio_file).expanduser().resolve(), args.language)
        output_path = Path(args.output).expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(draft, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        print(f"\nReview-only draft saved to: {output_path}")
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
