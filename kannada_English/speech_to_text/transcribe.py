"""Transcribe a saved Kannada or English recording with local Whisper."""

import argparse
import os
import shutil
import sys
from pathlib import Path

import imageio_ffmpeg
import whisper


MODULE_ROOT = Path(__file__).resolve().parents[1]
MODEL_CACHE = MODULE_ROOT / ".model_cache"
KANNADA_MODEL_ID = "vasista22/whisper-kannada-tiny"


def make_ffmpeg_available() -> None:
    """Expose imageio-ffmpeg's bundled executable as ffmpeg.exe for Whisper."""
    bundled_ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    ffmpeg_command = Path(sys.executable).resolve().parent / "ffmpeg.exe"

    # The bundled executable has a versioned filename. Whisper calls "ffmpeg",
    # so copy it into the virtual environment's Scripts folder once.
    if not ffmpeg_command.exists():
        shutil.copy2(bundled_ffmpeg, ffmpeg_command)

    current_path = os.environ.get("PATH", "")
    os.environ["PATH"] = str(ffmpeg_command.parent) + os.pathsep + current_path


def transcribe_kannada(audio_file: Path) -> str:
    """Use a Whisper model fine-tuned for Kannada speech and script."""
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline

    processor = AutoProcessor.from_pretrained(
        KANNADA_MODEL_ID,
        cache_dir=str(MODEL_CACHE),
    )
    model = AutoModelForSpeechSeq2Seq.from_pretrained(
        KANNADA_MODEL_ID,
        cache_dir=str(MODEL_CACHE),
        # This model repository publishes PyTorch weights (pytorch_model.bin).
        # Asking for safetensors makes Transformers probe a file this model
        # does not provide, which can leave an incomplete cache on Windows.
        use_safetensors=False,
    )
    model.config.forced_decoder_ids = processor.tokenizer.get_decoder_prompt_ids(
        language="kn",
        task="transcribe",
    )

    speech_to_text = pipeline(
        "automatic-speech-recognition",
        model=model,
        tokenizer=processor.tokenizer,
        feature_extractor=processor.feature_extractor,
        chunk_length_s=30,
        device=-1,
    )
    return speech_to_text(str(audio_file))["text"].strip()


def transcribe_english(audio_file: Path) -> str:
    """Use OpenAI Whisper's multilingual base model for English speech."""
    model = whisper.load_model(
        "base",
        device="cpu",
        download_root=str(MODEL_CACHE),
    )
    result = model.transcribe(
        str(audio_file),
        language="en",
        task="transcribe",
        fp16=False,
        verbose=False,
    )
    return result["text"].strip()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe a saved recording in Kannada or English using Whisper."
    )
    parser.add_argument("audio_file", help="Path to the saved audio recording")
    parser.add_argument(
        "--language",
        required=True,
        choices=("kn", "en"),
        help="Language spoken in the recording: kn for Kannada, en for English",
    )
    args = parser.parse_args()

    # Windows may default to cp1252, which cannot print Kannada characters.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    audio_file = Path(args.audio_file).expanduser().resolve()
    if not audio_file.is_file():
        parser.error(f"Audio file not found: {audio_file}")

    make_ffmpeg_available()
    language_name = "Kannada" if args.language == "kn" else "English"
    if args.language == "kn":
        print("Loading the Kannada-fine-tuned Whisper tiny model on CPU.")
        transcript = transcribe_kannada(audio_file)
    else:
        print("Loading the multilingual Whisper base model on CPU.")
        transcript = transcribe_english(audio_file)

    print("\nTranscript:")
    print(transcript if transcript else "(No speech was recognized.)")


if __name__ == "__main__":
    main()
