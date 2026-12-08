"""Extract a review-only fish listing draft from a speech transcript."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from sarvamai import SarvamAI


FIELDS = (
    "fish_type",
    "quantity",
    "price_per_kg",
    "catch_period",
    "ready_to_sell_time",
    "pickup_location",
)
VALID_CATCH_PERIODS = {"morning", "afternoon", "evening", None}


def _catch_period_from_kannada(transcript: str) -> str | None:
    """Recognize explicit Kannada time-of-day words without guessing."""
    explicit_periods = (
        ("morning", ("ಬೆಳಿಗ್ಗೆ", "ಬೆಳಗ್ಗೆ")),
        ("afternoon", ("ಮಧ್ಯಾಹ್ನ",)),
        ("evening", ("ಸಂಜೆ",)),
    )
    for period, words in explicit_periods:
        if any(word in transcript for word in words):
            return period
    return None


def extract_listing(transcript: str) -> dict[str, Any]:
    """Return a conservative draft; never guess missing listing details."""
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not set in this PowerShell session.")
    if not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    client = SarvamAI(api_subscription_key=api_key)
    response = client.chat.completions(
        model="sarvam-105b",
        temperature=0,
        max_tokens=500,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract only facts explicitly spoken in this fish listing transcript. "
                    "Return one JSON object with exactly these keys: fish_type, quantity, "
                    "price_per_kg, catch_period, ready_to_sell_time, and pickup_location. "
                    "Use a string for a stated value and null when it is missing or unclear. "
                    "Do not infer or invent any value. Keep quantity and price units in the "
                    "string, for example '5 kg' and '₹300 per kg'. Preserve a fish name in "
                    "the language/script spoken if unsure of its English equivalent. "
                    "If the transcript explicitly says 'Mixed Fish' or its direct equivalent, "
                    "set fish_type to 'Mixed Fish'; do not infer it from multiple fish names. "
                    "catch_period must be exactly morning, afternoon, evening, or null. "
                    "Recognize explicit Kannada period words too: ಬೆಳಿಗ್ಗೆ=morning, "
                    "ಮಧ್ಯಾಹ್ನ=afternoon, ಸಂಜೆ=evening. "
                    "ready_to_sell_time must preserve the stated time or phrase as spoken, "
                    "and be null if not stated. Do not extract availability end times or "
                    "calendar dates. For pickup_location, use only a place the speaker explicitly "
                    "names, such as a harbour, town, or market; return null if no pickup area is spoken."
                ),
            },
            {"role": "user", "content": transcript},
        ],
    )

    raw = response.choices[0].message.content
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("The model response was not a JSON object.")

    # The model may omit a field when the transcript does not mention it.
    # Treat omitted fields the same as null so the draft stays reviewable.
    data = {field: data.get(field) for field in FIELDS}

    for field in FIELDS:
        value = data[field]
        if value is not None and not isinstance(value, str):
            raise ValueError(f"The extracted {field} value was not text or null.")
    if data["catch_period"] not in VALID_CATCH_PERIODS:
        data["catch_period"] = None
    if data["catch_period"] is None:
        # The transcript is in the spoken language; preserve a clearly stated
        # Kannada catch period even if the model omits this one field.
        data["catch_period"] = _catch_period_from_kannada(transcript)

    # Nulls remain visibly blank for the fisher to fill in during review.
    data["review_required"] = True
    data["missing_fields"] = [field for field in FIELDS if data[field] is None]
    data["published"] = False
    return data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract a review-only fish listing draft from a transcript."
    )
    parser.add_argument("transcript", help="Transcript text, enclosed in quotation marks")
    parser.add_argument(
        "--output",
        default="fish-listing-draft.json",
        help="Where to save the draft JSON (default: fish-listing-draft.json)",
    )
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        draft = extract_listing(args.transcript)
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
