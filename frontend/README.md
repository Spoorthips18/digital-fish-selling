# SeaBasket frontend

Static HTML, CSS, and JavaScript screens for the fish marketplace. No Node packages are required.

## Run the integrated local demo

Start the Flask backend in one terminal from the repository root. Set `SARVAM_API_KEY` in that PowerShell session first; setup and start commands are in `backend/README.md`.

In a second PowerShell terminal, from the repository root, serve the frontend on the configured CORS origin:

```powershell
py -3.11 -m http.server 5500 --directory .\frontend
```

Open `http://127.0.0.1:5500/`. Use the exact `127.0.0.1` hostname (not `localhost`) because the backend CORS setting defaults to `http://127.0.0.1:5500`.

## Integrated paths

- `pages/register.html` and `pages/login.html` call the backend account endpoints and use its session cookie.
- After login, fisherman accounts open the fisher dashboard and customer accounts open the marketplace. Each account role sees its own navigation links and Messages.
- `pages/messages.html` supports translated typed messages, Kannada-English voice messages with both audio versions, and original-audio-only Tulu messages. Enter the other account's ID to load/send a conversation.
- Messages also includes an inbox list of recent conversation partners. It refreshes on page load, after sends, when requested, and periodically while open; selecting a customer opens the conversation.
- `pages/add-catch.html` sends voice recordings for a review-only draft, fills editable listing fields, and publishes only after the fisherman checks the confirmation box and submits the form.
- In Add today's catch, selecting Tulu hides the fish-detail inputs but keeps the photo section available. The fisherman previews and confirms the original recording, with an optional photo, to publish a voice-only listing; customers can view the photo, play the recording, or message the fisher. Tulu audio is not transcribed or translated.
- `pages/customer-dashboard.html` loads available fish listings from `GET /api/fish`, including fisher name, quantity, price, pickup area, ready time and photo when provided.
- Customers can order a quantity directly from a marketplace card. The page sends it to `POST /api/orders`; the backend checks available stock, creates a pending order, and reduces the listed quantity.
- After an order succeeds, the confirmation includes a link to message that listing's fisher. The Messages page fills the fisher's account ID and loads the conversation.
- Fishermen can open **Orders received** to see customer names, fish photos, ordered quantities, totals, order times and statuses. They can accept, reject or complete orders and message the customer.
- Customers can open **My Orders** to see their own fish photos, ordered quantities, prices, fisher, order time and current status, then message the fisher. The navigation badge shows their order count.
- A notification bell appears on the customer and fisherman portal pages. It shows unread messages and order events, refreshes every five seconds while the tab is visible, and opens the existing conversation or the matching order card. Use **Mark all as read** or select a notification to mark it read.
- Messages opened from an order retain that order context for typed, Kannada-English voice, and Tulu audio messages. Each participant gets an order-specific notification when the other sends a message; clicking it reopens the same conversation and order context.
- Kannada-English uses the Sarvam API key on the backend only. Voice processing and draft extraction use Sarvam credits.
- Tulu remains audio-only and saves the original recording through the marketplace message API.

## Demo steps

1. Register a customer account in one browser profile and a fisherman account in another profile or private window. Registration does not automatically sign in; log in after registering.
2. To test messaging, enter the other user's account ID on the Messages page, load the conversation, and send an English or Kannada typed or voice message. The receiver logs in to their account and loads the same conversation to play both voice files.
3. To test Tulu, use the Tulu panel on the Messages page. It uploads only the original audio.
4. To use voice fish entry, sign in as the fisherman, open Add today's catch, record audio, extract the draft, review/correct the fields, fill any missing required details, check the confirmation box, then publish. A successful publish opens the fisher dashboard and reloads the saved listing and photo.
5. Sign in as a customer, place an order from a live marketplace card, then open **My Orders** to see the order details and current status. Use **Message Fisherman** to open the existing typed/voice conversation.
6. Sign in as that fisherman and open **Orders received**. Accept or reject a pending order, or mark an accepted order completed. The customer portal refreshes order statuses automatically while open; both sides can message through the existing Messages page.
7. Leave the receiver signed in on any portal page. Send a message or place/update an order from the other account, then wait up to five seconds for the bell count or open the bell to see the notification. Click it to open the conversation or order.

## Current limits

- Customer marketplace browsing and ordering screens still use sample/demo data and need their own frontend-to-backend wiring.
- Account IDs are entered manually for this integration demo; there is no contact picker or conversation list UI.
- Calendar dates are optional and are never generated by the voice draft. The catch period and pickup area are stored as structured listing fields; ready-to-sell time maps to the listing's `availability_time`.
- The pickup area is added to the voice draft only when the speaker clearly says a place. For example, say: “Ten kilograms of mackerel, 250 rupees per kg, caught this morning, ready at 4 PM, pickup at Malpe harbour.” The fisherman must review and fill any missing field.
- The fish photo control requests the mobile browser's rear camera (`capture="environment"`) where supported. Browser/device behavior varies; a desktop may show its normal file chooser.
- Catch voice entry accepts Kannada and English for review-only draft extraction. When Tulu is selected, the details and photo fields are hidden; the fisherman can preview and confirm an audio-only listing. No Tulu transcription or translation runs. Customers can play the recording in the marketplace, but a voice-only listing has no order quantity or price and cannot be checked out through the normal order form.
- Local development uses Flask's development server and is not a public deployment setup.
