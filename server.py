#!/usr/bin/env python3
"""Restaurant takeaway ordering site.

Run:  python3 server.py            (defaults to port 8900)
      PORT=9000 python3 server.py

Square setup: copy .env.example to .env and fill in your credentials.
Orders are always saved locally (data/orders.json) and shown on /admin;
if Square is configured they are also pushed to Square as PICKUP orders.
"""
import json
import os
import random
import re
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(BASE_DIR, "data")
MENU_FILE = os.path.join(DATA_DIR, "menu.json")
ORDERS_FILE = os.path.join(DATA_DIR, "orders.json")

ORDERS_LOCK = threading.Lock()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def load_env():
    env = {}
    path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("SQUARE_ACCESS_TOKEN", "SQUARE_LOCATION_ID", "SQUARE_ENV", "ADMIN_PIN", "PORT"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


ENV = load_env()


def load_menu():
    with open(MENU_FILE) as f:
        return json.load(f)


def load_orders():
    if not os.path.exists(ORDERS_FILE):
        return []
    with open(ORDERS_FILE) as f:
        return json.load(f)


def save_orders(orders):
    tmp = ORDERS_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(orders, f, indent=2)
    os.replace(tmp, ORDERS_FILE)


def parse_hhmm(s):
    hour, _, minute = s.partition(":")
    return int(hour), int(minute)


def slot_label(hour, minute):
    ampm = "AM" if hour < 12 else "PM"
    display_hour = hour % 12 or 12
    return "%d:%02d %s" % (display_hour, minute, ampm)


def get_slots(date_str):
    """Return pickup slots for a YYYY-MM-DD date, honoring hours and lead time."""
    menu = load_menu()
    pickup = menu.get("pickup", {})
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return None
    today = datetime.now()
    days_ahead = int(pickup.get("days_ahead", 7))
    if day.date() < today.date() or day.date() > (today + timedelta(days=days_ahead)).date():
        return None
    day_name = DAY_NAMES[day.weekday()]
    if day_name in [d.lower() for d in pickup.get("closed_days", [])]:
        return {"date": date_str, "closed": True, "slots": []}

    hours = dict(pickup)
    hours.update((pickup.get("overrides") or {}).get(day_name, {}))
    open_h, open_m = parse_hhmm(hours.get("open", "11:00"))
    close_h, close_m = parse_hhmm(hours.get("close", "21:00"))
    step = int(pickup.get("slot_minutes", 15))
    lead = int(pickup.get("lead_minutes", 20))
    earliest = today + timedelta(minutes=lead)

    slots = []
    cursor = day.replace(hour=open_h, minute=open_m, second=0, microsecond=0)
    close_at = day.replace(hour=close_h, minute=close_m, second=0, microsecond=0)
    while cursor < close_at:
        if cursor >= earliest:
            slots.append({"value": cursor.strftime("%H:%M"), "label": slot_label(cursor.hour, cursor.minute)})
        cursor += timedelta(minutes=step)
    return {"date": date_str, "closed": False, "slots": slots}


def push_to_square(order):
    """Create the order in Square (Orders API, PICKUP fulfillment) so it shows
    up in the restaurant's Square Dashboard / POS app."""
    token = ENV.get("SQUARE_ACCESS_TOKEN")
    location_id = ENV.get("SQUARE_LOCATION_ID")
    if not token or not location_id:
        return {"pushed": False, "reason": "Square not configured (see .env.example)"}

    base = ("https://connect.squareup.com"
            if ENV.get("SQUARE_ENV", "sandbox").lower() == "production"
            else "https://connect.squareupsandbox.com")
    currency = load_menu().get("restaurant", {}).get("currency", "USD")

    pickup_details = {
        "pickup_at": order["pickup_at"],
        "recipient": {"display_name": order["name"]},
        "note": order.get("note") or "",
    }
    phone = re.sub(r"[^0-9+]", "", order.get("phone", ""))
    if len(phone) >= 8:
        pickup_details["recipient"]["phone_number"] = phone

    payload = {
        "idempotency_key": order["id"] + "-" + order["created_at"],
        "order": {
            "location_id": location_id,
            "reference_id": order["id"],
            "line_items": [
                {
                    "name": item["name"],
                    "quantity": str(item["qty"]),
                    "base_price_money": {"amount": item["price"], "currency": currency},
                }
                for item in order["items"]
            ],
            "fulfillments": [{"type": "PICKUP", "state": "PROPOSED", "pickup_details": pickup_details}],
        },
    }
    req = urllib.request.Request(
        base + "/v2/orders",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Square-Version": "2025-01-23",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
            return {"pushed": True, "square_order_id": data.get("order", {}).get("id")}
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:400]
        return {"pushed": False, "reason": "Square API error %d: %s" % (e.code, detail)}
    except Exception as e:
        return {"pushed": False, "reason": "Square request failed: %s" % e}


def make_order_id():
    return "".join(random.choices("ABCDEFGHJKMNPQRSTUVWXYZ23456789", k=6))


def create_order(body):
    menu = load_menu()
    items_by_id = {}
    for category in menu.get("categories", []):
        for item in category.get("items", []):
            items_by_id[item["id"]] = item

    name = str(body.get("name", "")).strip()[:80]
    phone = str(body.get("phone", "")).strip()[:30]
    note = str(body.get("note", "")).strip()[:300]
    date_str = str(body.get("date", ""))
    time_str = str(body.get("time", ""))
    raw_items = body.get("items", [])

    if not name:
        return None, "Please enter your name."
    if not phone:
        return None, "Please enter a phone number."
    if not raw_items:
        return None, "Your order is empty."

    slots = get_slots(date_str)
    if not slots or slots["closed"] or time_str not in [s["value"] for s in slots["slots"]]:
        return None, "That pickup time is no longer available — please pick another."

    order_items = []
    total = 0
    for raw in raw_items:
        item = items_by_id.get(str(raw.get("id")))
        try:
            qty = int(raw.get("qty", 0))
        except (TypeError, ValueError):
            qty = 0
        if not item or qty < 1 or qty > 50:
            return None, "One of the items in your cart is invalid."
        order_items.append({"id": item["id"], "name": item["name"], "qty": qty, "price": item["price"]})
        total += item["price"] * qty

    hour, minute = parse_hhmm(time_str)
    local_tz = datetime.now().astimezone().tzinfo
    pickup_at = datetime.strptime(date_str, "%Y-%m-%d").replace(
        hour=hour, minute=minute, tzinfo=local_tz)

    order = {
        "id": make_order_id(),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "new",
        "name": name,
        "phone": phone,
        "note": note,
        "pickup_date": date_str,
        "pickup_time": time_str,
        "pickup_label": slot_label(hour, minute),
        "pickup_at": pickup_at.isoformat(timespec="seconds"),
        "items": order_items,
        "total": total,
    }
    order["square"] = push_to_square(order)

    with ORDERS_LOCK:
        orders = load_orders()
        orders.append(order)
        save_orders(orders)
    return order, None


class Handler(BaseHTTPRequestHandler):
    server_version = "RestaurantSite/1.0"

    def send_json(self, obj, status=200):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, relpath):
        path = os.path.realpath(os.path.join(PUBLIC_DIR, relpath.lstrip("/")))
        if not path.startswith(os.path.realpath(PUBLIC_DIR)) or not os.path.isfile(path):
            self.send_json({"error": "Not found"}, 404)
            return
        ext = os.path.splitext(path)[1].lower()
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def admin_ok(self):
        pin = ENV.get("ADMIN_PIN")
        if not pin:
            return True
        return self.headers.get("X-Admin-Pin", "") == pin

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length <= 0 or length > 100_000:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        if route == "/":
            self.send_file("index.html")
        elif route == "/admin":
            self.send_file("admin.html")
        elif route == "/api/menu":
            self.send_json(load_menu())
        elif route == "/api/slots":
            date_str = parse_qs(parsed.query).get("date", [""])[0]
            slots = get_slots(date_str)
            if slots is None:
                self.send_json({"error": "Invalid date"}, 400)
            else:
                self.send_json(slots)
        elif route == "/api/orders":
            if not self.admin_ok():
                self.send_json({"error": "PIN required"}, 401)
                return
            with ORDERS_LOCK:
                orders = load_orders()
            orders.sort(key=lambda o: o["created_at"], reverse=True)
            self.send_json({"orders": orders, "square_configured": bool(ENV.get("SQUARE_ACCESS_TOKEN"))})
        else:
            self.send_file(route)

    def do_POST(self):
        route = urlparse(self.path).path
        if route == "/api/orders":
            body = self.read_body()
            if body is None:
                self.send_json({"error": "Bad request"}, 400)
                return
            order, err = create_order(body)
            if err:
                self.send_json({"error": err}, 400)
            else:
                self.send_json({"order": order}, 201)
            return

        match = re.fullmatch(r"/api/orders/([A-Z0-9]+)/status", route)
        if match:
            if not self.admin_ok():
                self.send_json({"error": "PIN required"}, 401)
                return
            body = self.read_body() or {}
            status = body.get("status")
            if status not in ("new", "preparing", "ready", "completed"):
                self.send_json({"error": "Invalid status"}, 400)
                return
            with ORDERS_LOCK:
                orders = load_orders()
                for order in orders:
                    if order["id"] == match.group(1):
                        order["status"] = status
                        save_orders(orders)
                        self.send_json({"order": order})
                        return
            self.send_json({"error": "Order not found"}, 404)
            return

        self.send_json({"error": "Not found"}, 404)

    def do_DELETE(self):
        route = urlparse(self.path).path
        match = re.fullmatch(r"/api/orders/([A-Z0-9]+)", route)
        if not match:
            self.send_json({"error": "Not found"}, 404)
            return
        if not self.admin_ok():
            self.send_json({"error": "PIN required"}, 401)
            return
        with ORDERS_LOCK:
            orders = load_orders()
            remaining = [o for o in orders if o["id"] != match.group(1)]
            if len(remaining) == len(orders):
                self.send_json({"error": "Order not found"}, 404)
                return
            save_orders(remaining)
        self.send_json({"deleted": match.group(1)})

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))


def main():
    port = int(ENV.get("PORT", 8900))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    square = "configured (%s)" % ENV.get("SQUARE_ENV", "sandbox") if ENV.get("SQUARE_ACCESS_TOKEN") else "not configured — orders stay local"
    print("Restaurant site running:  http://localhost:%d" % port)
    print("Order dashboard:          http://localhost:%d/admin" % port)
    print("Square integration:       %s" % square)
    server.serve_forever()


if __name__ == "__main__":
    main()
