"""Translate short text between Kannada and English using Sarvam AI."""

import argparse
import os
import sys

from sarvamai import SarvamAI


LANGUAGE_CODES = {
    "kn": "kn-IN",
    "en": "en-IN",
}


def translate_text(text: str, source_language: str, target_language: str) -> str:
    """Return a formal Kannada-English translation of text."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError(
            "SARVAM_API_KEY is not set. Load it from the local .env file first."
        )

    if source_language not in LANGUAGE_CODES or target_language not in LANGUAGE_CODES:
        raise ValueError("Languages must be 'kn' (Kannada) or 'en' (English).")
    if source_language == target_language:
        raise ValueError("Choose different source and target languages.")
    if not text.strip():
        raise ValueError("Text to translate cannot be empty.")

    client = SarvamAI(api_subscription_key=api_key)
    response = client.text.translate(
        input=text,
        source_language_code=LANGUAGE_CODES[source_language],
        target_language_code=LANGUAGE_CODES[target_language],
        model="mayura:v1",
        mode="formal",
    )
    return response.translated_text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Translate text between Kannada and English using Sarvam AI."
    )
    parser.add_argument("text", help="Text to translate; put it in quotation marks")
    parser.add_argument(
        "--from-language", required=True, choices=("kn", "en"),
        help="Source language: kn for Kannada or en for English",
    )
    parser.add_argument(
        "--to-language", required=True, choices=("kn", "en"),
        help="Target language: kn for Kannada or en for English",
    )
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        print(translate_text(args.text, args.from_language, args.to_language))
    except Exception as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
