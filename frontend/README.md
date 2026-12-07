# SeaBasket frontend

Static HTML, CSS, and JavaScript screens for the fish marketplace frontend.

## Open the frontend

Open `index.html` in a browser, or open the repository in Visual Studio Code and use a local preview extension such as Live Server. No frontend package installation is needed.

## Main pages

- `index.html` — public homepage
- `pages/register.html` and `pages/login.html` — account interface demos
- `pages/fisher-dashboard.html` — fisher overview
- `pages/add-catch.html` — catch listing form and image preview
- `pages/customer-dashboard.html` — sample fish marketplace listings
- `pages/fish-details.html` and `pages/order.html` — fish details and order request demos
- `pages/messages.html` — text, Kannada-English voice integration interface, and Tulu audio recording interface

## Integration notes

- The forms and sample listings are frontend demos. They do not authenticate users, save catch listings, send orders, or deliver messages.
- Set `API_BASE_URL` in `js/config.js` when the Flask backend endpoint is agreed. Frontend scripts can read it from `window.SEA_BASKET_CONFIG.API_BASE_URL`.
- Kannada-English voice UI dispatches `seabasket:kannada-voice-request` when activated. Member 3 can connect their voice module to that event.
- The Tulu audio interface records or selects an audio file and dispatches `seabasket:tulu-audio-ready` with the `File` when Send audio is selected. Member 4 can upload and deliver that audio. No speech-to-text conversion is included.
- The catch form's voice-entry option is a UI handoff point for Member 3.

## Manual review checklist

1. Open `index.html` and follow **Today's catch**, **Log in**, and **For fishers**.
2. On the fisher dashboard, open **Add today's catch**. Try the Mixed fish selection, choose a photo, and submit valid sample details.
3. Open the marketplace, search for `mackerel`, then follow a listing to details and the order form.
4. On Messages, submit a sample text. Try the Kannada-English interface. For Tulu audio, allow microphone access or select an audio file, preview it, and clear it.
5. Resize the browser to a narrow mobile width and check that navigation, forms, cards, and messages remain usable.
