# Fish Marketplace Backend

Flask API for the fish marketplace project. The SQLite database is created automatically when the app starts.

## Run locally

From the repository root, set up the backend environment once:

```powershell
py -3.11 -m venv .\backend\.venv
& ".\backend\.venv\Scripts\python.exe" -m pip install -r .\backend\requirements.txt
```

Load the Sarvam key from the ignored module `.env` file, then start Flask:

```powershell
$env:SARVAM_API_KEY = (Get-Content .\kannada_English\.env | Where-Object { $_ -match '^SARVAM_API_KEY=' } | Select-Object -First 1) -replace '^SARVAM_API_KEY=', ''
& ".\backend\.venv\Scripts\python.exe" ".\backend\app.py"
```

Open `http://127.0.0.1:5000/api/health` to confirm that the API is running. The same app serves Kannada-English processing routes under `/kannada-english/`.

## Account API (Stage 5)

All request and response bodies use JSON.

### Register

`POST /api/register`

```json
{
  "name": "Asha",
  "email": "asha@example.com",
  "phone": "9876543210",
  "password": "a-strong-password",
  "role": "customer"
}
```

`role` must be `customer` or `fisherman`. A successful response has status `201` and returns the public user fields. The password is never returned.

### Log in

`POST /api/login`

```json
{
  "email": "asha@example.com",
  "password": "a-strong-password"
}
```

A successful login sets an HTTP-only session cookie. Browser clients should send credentials with later requests (for `fetch`, use `credentials: "include"`).

### Current profile

`GET /api/users/profile`

Requires the session cookie from login. Returns `401` if the user is not logged in.

## Session secret

For local use, the app generates a secret key when it starts. That means sessions end when the app restarts. Set `FISH_MARKETPLACE_SECRET_KEY` to a private, stable value before deployment; never commit the secret. Set `SESSION_COOKIE_SECURE=1` when serving over HTTPS.

## Fish listings API (Stage 6)

Listing creation, changes, and deletion require a logged-in account with the `fisherman` role. These requests must include the login session cookie. Fishers can create listings; customers cannot.

### Create a listing

`POST /api/fish`

```json
{
  "fish_name": "Mackerel",
  "description": "Fresh catch from this morning",
  "quantity": 5,
  "price": 240,
  "catch_period": "morning",
  "pickup_location": "Malpe harbour",
  "catch_date": "2026-12-06",
  "availability_date": "2026-12-06",
  "availability_time": "16:30"
}
```

`fish_name`, `quantity`, and `price` are required. `catch_period` (`morning`, `afternoon`, or `evening`), `pickup_location`, date/time, and description are optional. Dates are not filled automatically. The server sets the owner from the logged-in account; clients cannot choose a different owner or image path.

### Browse listings

`GET /api/fish` returns available listings publicly. A fisherman can use `GET /api/fish?mine=true` with their login cookie to see all their own listings, including unavailable ones.

`GET /api/fish/<id>` returns a listing's details. Non-available listings are visible only to their owner.

### Update and delete

`PUT /api/fish/<id>` updates the fields supplied in the JSON object; omitted fields keep their current values. Only the listing's owner can update or delete it.

`DELETE /api/fish/<id>` deletes an owned listing. A listing referenced by an order cannot be deleted; the API returns `409` in that case.

Responses wrap a single listing as `{ "fish": { ... } }`. List responses use `{ "fish": [ ... ], "count": n }`. Invalid input returns `400`; unauthenticated writes return `401`; non-fisherman writes return `403`; inaccessible or missing listings return `404`.

## Fish photo upload (Stage 7)

A fisherman can upload or replace the photo for their own listing using multipart form data:

`POST /api/fish/<id>/image`

Include the active login session cookie and a file field named `image`. JPG, PNG, and WebP are accepted, up to 5 MiB. The server checks both the extension and image file signature, generates its own filename, and stores the relative path in SQLite. Uploaded files are kept in `uploads/fish/` and excluded from Git.

A successful response contains an `image_url`, for example `/api/fish/12/image`. Use that URL to retrieve the photo. Available listing photos can be viewed publicly; non-available listing photos are limited to their owner. Replacing a photo or deleting its listing removes the previous stored image.

## Fish search and availability (Stage 8)

`GET /api/fish/search` returns available listings. Add any of these query parameters:

- `q`: match part of the fish name, for example `?q=mack`.
- `min_price` and `max_price`: inclusive price limits, for example `?min_price=100&max_price=300`.
- `availability_date`: exact date in `YYYY-MM-DD` format.
- `availability_time`: exact time in `HH:MM` or `HH:MM:SS` format.

Filters can be combined, for example `/api/fish/search?q=mackerel&max_price=250&availability_date=2026-12-06`. Invalid filters return `400`. Listing creation and updates also validate the catch date, availability date, and availability time.

## Orders API (Stage 9)

Customers place orders with `POST /api/orders` using their login session. The request body contains an `items` array with a `fish_id` and requested `quantity` for each listing:

```json
{
  "items": [
    {"fish_id": 12, "quantity": 2}
  ]
}
```

An order can contain listings from one fisherman. The server checks availability and stock, records each item's price at checkout, calculates the total, and reduces the listing quantity in one database transaction. If stock is exhausted, the listing status becomes `sold`.

`GET /api/orders` returns the logged-in customer's order history or, for a fisherman, orders containing their listings. `GET /api/orders/<id>` returns one order to its customer or fulfilling fisherman.

For `PUT /api/orders/<id>/status`, send `{ "order_status": "..." }`. A customer can cancel a pending order. The fisherman can confirm or cancel a pending order, then mark a confirmed order completed. Other status transitions are rejected.

## Messages and audio API (Stage 10)

All messaging endpoints require a logged-in account. A user can read only conversations they participate in, and only the sender or receiver can retrieve an audio file.

### Send a text message

`POST /api/messages` with JSON:

```json
{
  "receiver_id": 8,
  "message_text": "Your fish is ready for pickup."
}
```

### Read a conversation

`GET /api/messages?with_user=8` returns the messages exchanged with account 8, oldest first. Audio messages include an `audio_url` for playback.

### Send an audio recording

`POST /api/messages/audio` using multipart form data with fields `receiver_id`, `audio` (the recording), optional `message_type` (`audio` or `voice`), and optional `message_text` for text already supplied by the voice module. Supported formats are MP3, WAV, M4A, OGG, and WebM, up to 10 MiB.

A Tulu recording can be sent with `message_type=audio` and no `message_text`. The backend stores and returns the original audio; it does not translate or transcribe it. Audio files are stored under `uploads/audio/` with generated filenames and are excluded from Git.

Retrieve a recording with `GET /api/messages/audio/<message_id>` using the sender's or receiver's session cookie.

### Kannada-English translated text and voice

`POST /api/messages/translated-text` accepts JSON fields `receiver_id`, `message_text`, `source_language`, and `target_language` (`kn` or `en`). It translates and stores the source and translated text in one conversation message.

`POST /api/messages/translated-audio` accepts multipart fields `receiver_id`, `language` (`kn` or `en`), and `audio`. It transcribes, translates, synthesizes the translated speech, and stores one authenticated message record with the original recording, transcript, translated text, and translated speech. This uses Sarvam services and consumes account credits.

`GET /api/messages?with_user=<id>` includes `source_language`, `target_language`, `translated_text`, and, for translated voice messages, `audio_url` and `translated_audio_url`. Both audio URLs require the sender's or receiver's login session.

The independent Kannada-English draft/translation endpoints are also mounted under `/kannada-english/`; for example, `POST /kannada-english/api/fish-listing/draft`. Draft extraction requires a logged-in fisherman. It returns a review-only draft and never publishes a listing.

## API checks and frontend connection (Stage 11)

The frontend now calls the login, message, translated-voice, listing-draft, and fish-listing APIs. The marketplace browse and order screens remain frontend demos and need their own backend wiring if those pages are part of the final demonstration.

Run the test suite from the `backend/` directory with the backend environment:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use temporary databases and upload folders; they do not add sample accounts or files to the project's working database.

### Browser session and JSON requests

The API allows credentialed requests from one configured frontend origin. The default is `http://127.0.0.1:5500` (for example, VS Code Live Server). Set `FRONTEND_ORIGIN` to the exact frontend origin, including scheme and port, before starting Flask if the frontend uses a different address. Do not use `*` with cookie-based login.

After login, browser requests must include credentials so the session cookie is sent:

```javascript
const response = await fetch("http://127.0.0.1:5000/api/fish", {
  credentials: "include"
});
const result = await response.json();
```

Use the same `credentials: "include"` option when logging in, placing orders, sending messages, or uploading audio. For audio, send a `FormData` object with `receiver_id`, `audio`, and optional `message_type`; let the browser set the multipart content type.
