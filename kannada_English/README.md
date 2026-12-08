# Kannada-English voice module

Member 3's Kannada-English communication and voice fish-entry module. It uses the marketplace Flask app and database for integrated messages/listings; the module's standalone Flask app remains available for independent experiments.

## Features

- Browser audio recording and preview in the main Messages and Add Catch pages.
- Kannada and English speech transcription using Sarvam Saaras.
- Kannada ↔ English typed translation and translated voice messaging.
- Both original recording and translated speech are stored with one authenticated conversation message. Conversation history includes original transcript, translated text, and separate audio URLs.
- Voice fish-entry drafts extract fish type, quantity, price per kg, catch period (morning/afternoon/evening), and ready-to-sell time.
- Draft values fill editable form fields. Calendar dates remain blank unless the fisherman enters them. A confirmation checkbox is required before publishing.
- Mixed Fish is supported. Tulu stays in Member 4's audio-only path.

## Dependencies and API key

The main backend installs the smaller integration dependency set from `backend/requirements.txt`, including `sarvamai`. The module's standalone environment requirements also include optional local Whisper dependencies.

Keep `SARVAM_API_KEY` in the ignored `.env` file or backend environment. Never put it in frontend JavaScript or commit it. To load the local key in PowerShell from the repository root:

```powershell
$env:SARVAM_API_KEY = (Get-Content .\kannada_English\.env | Where-Object { $_ -match '^SARVAM_API_KEY=' } | Select-Object -First 1) -replace '^SARVAM_API_KEY=', ''
```

Sarvam transcription, translation, TTS, and fish extraction use account credits. The optional local Whisper path may not run on this Windows laptop because Smart App Control blocked PyTorch DLLs. Do not disable Windows security for it.

## Run the integrated app

From the repository root, create the backend environment and install its requirements once:

```powershell
py -3.11 -m venv .\backend\.venv
& ".\backend\.venv\Scripts\python.exe" -m pip install -r .\backend\requirements.txt
```

In one PowerShell terminal, load the key and start Flask:

```powershell
$env:SARVAM_API_KEY = (Get-Content .\kannada_English\.env | Where-Object { $_ -match '^SARVAM_API_KEY=' } | Select-Object -First 1) -replace '^SARVAM_API_KEY=', ''
& ".\backend\.venv\Scripts\python.exe" ".\backend\app.py"
```

In a second terminal, serve the frontend on the configured CORS origin:

```powershell
py -3.11 -m http.server 5500 --directory .\frontend
```

Open `http://127.0.0.1:5500/`. Register then log in. For a messaging demonstration, create a customer and fisherman account in separate browser profiles, enter the other account's ID on the Messages page, and send a typed or voice message. For voice fish entry, log in as the fisherman and use Add today's catch. The module API key stays on the backend.

The backend's general health endpoint is `http://127.0.0.1:5000/api/health`. The Kannada-English health endpoint is `/kannada-english/api/health` and requires login when mounted in the marketplace app.

## Integrated API routes

The marketplace `backend/app.py` mounts this module at `/kannada-english` and requires a session. Fish draft extraction additionally requires a fisherman account.

| Method and path | Input | Purpose |
|---|---|---|
| `POST /api/messages/translated-text` | JSON `receiver_id`, `message_text`, `source_language`, `target_language` | Translate and save a typed conversation message |
| `POST /api/messages/translated-audio` | Multipart `receiver_id`, `language` (`kn`/`en`), `audio` | Transcribe, translate, synthesize, and save both audio versions in one conversation message |
| `GET /api/messages?with_user=<id>` | Authenticated session | Read conversation including translation metadata |
| `GET /api/messages/audio/<id>` | Authenticated sender/receiver | Play original audio |
| `GET /api/messages/audio/<id>/translated` | Authenticated sender/receiver | Play translated TTS audio |
| `POST /kannada-english/api/translate` | JSON `text`, `source_language`, `target_language` | Translate text without saving a message |
| `POST /kannada-english/api/fish-listing/draft` | Multipart `audio`, `language` (`kn`/`en`) | Return a review-only fish draft; never publishes |

The main backend also stores `catch_period` and `pickup_location` on fish listings. The listing's ready-to-sell time maps to its existing `availability_time` field. Missing calendar dates remain empty; they are not inferred by the voice module.

The module's standalone Flask endpoints and CLI scripts are still available for isolated experiments. When the Blueprint is mounted in the marketplace app, use the integrated message endpoints above for conversation persistence and access-controlled audio playback.

## Safety and limits

- Saaras REST transcription accepts clips up to 30 seconds; the marketplace backend caps uploads at 10 MiB.
- Voice processing calls transcription, translation, and TTS; test with short clips to conserve credits.
- Fish names, quantities, and prices can be mistranscribed. The fisherman must review/correct every draft before the explicit publish action.
- Flask's development server is for local testing. Keep authentication, session protections, CORS allowlists, and secure secret configuration for deployment.
