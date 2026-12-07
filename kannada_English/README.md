# Kannada-English Voice Module

This folder contains Member 3's standalone Kannada-English voice features. It is designed to be called by the main website without using or changing the main site's database.

## Features implemented

- Browser recording and local playback/download in `recording/recorder.html`.
- Speech transcription with local Whisper (`speech_to_text/transcribe.py`) and Sarvam Saaras (`speech_to_text/sarvam_transcribe.py`).
- Kannada ↔ English text translation (`translation/translate_text.py`).
- Kannada and English text-to-speech (`text_to_speech/synthesize.py`).
- Voice messages that return the original transcript, translated text, original audio, and translated WAV (`voice_messaging/process_voice_message.py`).
- Fish listing draft extraction from text or a short recording. Fields: fish type, quantity, price per kg, catch period, and ready-to-sell time. Missing fields stay blank; drafts are review-only and never published automatically.
- A standalone JSON draft review page (`fish_voice_entry/review_draft.html`).
- Flask API in `app.py`.

## Setup

Use Python 3.11 and create the module virtual environment from the repository root:

```powershell
py -3.11 -m venv .\kannada_English\.venv
& ".\kannada_English\.venv\Scripts\python.exe" -m pip install -r .\kannada_English\requirements.txt
```

The first Whisper or Sarvam API call may download or use model/service resources. Local Whisper runs on the computer. Sarvam translation, transcription, and TTS are cloud APIs and spend the account's shared credits. Check the Sarvam dashboard balance before demonstrations; do not add paid credits if using free credits only.

Set the API key in PowerShell without putting it in source code:

```powershell
$env:SARVAM_API_KEY = (Get-Content .\kannada_English\.env | Where-Object { $_ -like 'SARVAM_API_KEY=*' }) -replace '^SARVAM_API_KEY=', ''
```

The `.env` file is ignored by Git. Never commit it or share the key. A new PowerShell window needs the variable loaded again.

## Run the Flask API locally

From the repository root, with `SARVAM_API_KEY` set:

```powershell
& ".\kannada_English\.venv\Scripts\python.exe" ".\kannada_English\app.py"
```

The development server listens only on `127.0.0.1:5000`. It has no user authentication and is for local integration/testing; do not expose it to the public internet as-is. Audio upload size is capped at 15 MB. Saaras REST transcription accepts clips up to 30 seconds.

## Flask endpoints

| Method and path | Input | Response |
|---|---|---|
| `GET /api/health` | None | `{"status":"ok","module":"kannada_english"}` |
| `POST /api/translate` | JSON: `text`, `source_language`, `target_language` (`kn` or `en`) | Original text and translated text |
| `POST /api/voice-message` | Multipart fields: `audio` file and `language` (`kn` or `en`) | Original transcript, translated text, original audio filename, and `translated_audio_url` |
| `GET /api/voice-message/audio/<message_id>` | Message ID returned by voice endpoint | Translated speech as WAV |
| `POST /api/fish-listing/draft` | Multipart fields: `audio` file and `language` (`kn` or `en`) | Transcript and review-only listing fields; `published` remains `false` |
| `GET /fish-entry-review` | None | Standalone JSON review page |

### Text translation example

```http
POST /api/translate
Content-Type: application/json

{"text":"Fresh fish is available today.","source_language":"en","target_language":"kn"}
```

Example response:

```json
{
  "original_text": "Fresh fish is available today.",
  "source_language": "en",
  "target_language": "kn",
  "translated_text": "ಇಂದು ತಾಜಾ ಮೀನು ಲಭ್ಯವಿದೆ."
}
```

### Audio upload example

```powershell
curl.exe -X POST `
  -F "audio=@$env:USERPROFILE\Downloads\voice-recording.webm" `
  -F "language=kn" `
  http://127.0.0.1:5000/api/voice-message
```

Send the returned `translated_audio_url` to the browser with the Flask origin, for example `http://127.0.0.1:5000` + the returned path.

## Fish listing draft format

The voice draft response contains:

```json
{
  "fish_type": "ಬಂಗುಡೆ ಮೀನು",
  "quantity": "10 kg",
  "price_per_kg": "₹250 per kg",
  "catch_period": "morning",
  "ready_to_sell_time": "4 PM",
  "review_required": true,
  "missing_fields": [],
  "published": false,
  "transcript": "...",
  "source_audio_filename": "voice-recording.webm"
}
```

All extracted values must be checked and corrected by the fisherman. The module does not collect calendar dates or availability end times. If a value is not heard or is unclear, it remains `null` and is listed in `missing_fields`.

The standalone review page currently loads a JSON file selected by the user and downloads a corrected JSON draft. The main frontend can instead render the JSON from `/api/fish-listing/draft` directly into its own form. There is no listing submission or database write endpoint in this module.

## Integration notes for Members 1 and 2

- Member 1 can send recorded audio as multipart form data to the voice or fish draft endpoint. Use language code `kn` or `en`.
- Member 1 should show the original recording, transcript, translated text, and translated audio URL returned by `/api/voice-message`.
- For listings, render the returned five listing fields as editable form inputs. Keep null fields blank, mark the form as requiring confirmation, and submit only through the main website's approved listing flow after the fisher confirms.
- Member 2 can mount these routes in the main Flask app or call this module as a separate service. This module does not create or duplicate the main website's database.
- Keep `SARVAM_API_KEY` on the backend. Never put it in browser JavaScript or send it to the frontend.
- Agree on the final route prefixes and deployment arrangement with the repository owner before main-site integration.

## Known limitations

- Sarvam calls require an internet connection and consume shared credits. Each voice message uses transcription, translation, and TTS calls; each fish draft uses transcription and extraction calls.
- Short voice transcription and translations can still make mistakes. Fish names, quantities, and prices must be reviewed by a person before listing.
- Saaras REST audio processing is limited to 30 seconds per request in this module.
- Local Whisper is an optional offline path, but this laptop's Windows Smart App Control blocked some PyTorch DLLs during later model tests. Do not disable Windows security to make the optional path work.
- Flask currently uses its development server with no authentication. Deploy it behind the main application's normal authentication and security controls before wider use.
