# Restaurant Takeaway Site

A website for your restaurant: customers browse the menu with prices, add items
to a cart, and book a pickup time for takeaway. The restaurant sees every order
on a live dashboard (with a new-order sound), and orders can also be pushed
straight into your **Square** account so they appear in the Square Dashboard /
Square POS app.

No installs needed — it runs on the Python that comes with your Mac.

## Run it

```bash
cd ~/restaurant-site
python3 server.py
```

- Customer site: http://localhost:8900
- Restaurant dashboard: http://localhost:8900/admin

Keep `server.py` running while taking orders. Orders are saved in
`data/orders.json` so nothing is lost if you restart.

## Edit your menu, prices and hours

Everything lives in `data/menu.json`:

- `restaurant` — name, tagline, phone, address, currency (`USD`, `EUR`, `GBP`, `AUD`…)
- `pickup` — opening hours (`open`/`close`, 24h format), slot length in minutes,
  `lead_minutes` (minimum notice before pickup), `days_ahead` (how far ahead
  customers can book), `closed_days` (e.g. `["monday"]`)
- `categories` — your menu. **Prices are in cents** (e.g. `1850` = $18.50).
  Each item needs a unique `id`, a `name`, and a `price`; `desc` is optional.

Save the file and refresh the browser — no restart needed.

## Link with Square

1. Sign in at https://developer.squareup.com/apps with your Square account and
   create an application.
2. Copy `.env.example` to `.env` and paste in your **Access Token** and
   **Location ID** (both shown in the developer app pages).
3. Start with `SQUARE_ENV=sandbox` to test safely, then switch to
   `SQUARE_ENV=production` with your production token when you're ready.
4. Restart `python3 server.py`.

Every new booking is then created in Square as a **pickup order** (customer
name, phone, items, prices, pickup time, kitchen note), so it shows up in your
Square Dashboard → Orders and in the Square POS app. The dashboard card shows
"✓ Sent to Square" on each order, or a warning with the reason if Square
rejected it. Payment is taken at pickup through your Square POS as usual.

## The order dashboard (/admin)

- Auto-refreshes every 5 seconds; new orders flash and (if you tap "Sound on"
  once) play a chime.
- Move orders through **New → Preparing → Ready → Picked up** with one tap.
- The 🗑 button permanently deletes an order (mistakes, tests) after a
  confirmation prompt. If the order was already pushed to Square, cancel it
  there too — deleting here doesn't touch Square.
- Set `ADMIN_PIN` in `.env` to require a staff PIN on this page — do this
  before putting the site on the internet.

## Going live on the internet

This runs on your computer. To let customers reach it from anywhere, either
keep it running on a machine at the restaurant and use a tunnel/static-IP
setup, or host it on a small cloud server. Set `ADMIN_PIN` first.
