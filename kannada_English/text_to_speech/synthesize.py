"""Generate Kannada or English speech audio with Sarvam Bulbul."""

import argparse
import os
import sys
from pathlib import Path

from sarvamai import SarvamAI
from sarvamai.play import save


LANGUAGE_CODES = {"kn": "kn-IN", "en": "en-IN"}


def synthesize_speech(text: str, language: str, output_file: Path) -> None:
    """Save generated speech as a WAV file at output_file."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set in this PowerShell session.")
    if language not in LANGUAGE_CODES:
        raise ValueError("Language must be 'kn' (Kannada) or 'en' (English).")
    if not text.strip():
        raise ValueError("Text to speak cannot be empty.")

    client = SarvamAI(api_subscription_key=api_key)
    response = client.text_to_speech.convert(
        text=text,
        language_code=LANGUAGE_CODES[language],
        model="bulbul:v4-flash",
        # This named voice is one of the v4 personas; the language_code
        # controls whether the generated words are Kannada or English.
        speaker="shubh_enhi_ads",
    )
    output_file.parent.mkdir(parents=True, exist_ok=True)
    save(response, str(output_file))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a Kannada or English WAV file from text."
    )
    parser.add_argument("text", help="Text to speak; put it in quotation marks")
    parser.add_argument("--language", required=True, choices=("kn", "en"))
    parser.add_argument("--output", default="translated-speech.wav")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        output_file = Path(args.output).expanduser().resolve()
        synthesize_speech(args.text, args.language, output_file)
        print(f"Audio saved to: {output_file}")
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
