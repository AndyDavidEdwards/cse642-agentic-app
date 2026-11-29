"""Payments: Stripe Checkout for the offers the career wiki marks "- Checkout: yes".

Off unless two things are true:
  1. the wiki's "## Payments" says "Status: on" (synced into offers.json by scripts/sync_landing.py)
  2. backend/.env has STRIPE_SECRET_KEY (sk_test_... for testing, sk_live_... for real money)

The amount always comes from offers.json, never from the browser, so a visitor cannot change it.
Talks to Stripe's REST API with httpx, so no extra package is needed.
"""
import json
import os
import re
from pathlib import Path

import httpx

OFFERS_FILE = Path(__file__).with_name("offers.json")
STRIPE_CHECKOUT = "https://api.stripe.com/v1/checkout/sessions"
LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")


class PaymentError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _config() -> dict:
    try:
        return json.loads(OFFERS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"enabled": False, "currency": "usd", "offers": []}


def _key_mode() -> str:
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if key.startswith("sk_live_"):
        return "live"
    if key.startswith("sk_test_"):
        return "test"
    return "none"


def status() -> dict:
    """What the page and the health check need to know. Never includes the key."""
    cfg = _config()
    mode = _key_mode()
    return {"switch": "on" if cfg.get("enabled") else "off", "key": mode,
            "ready": bool(cfg.get("enabled")) and mode != "none"}


def _allowed_origin(origin: str) -> bool:
    site = os.getenv("SITE_URL", "").rstrip("/")
    return bool(origin) and (origin == site or bool(LOCAL_ORIGIN.match(origin)))


async def create_checkout(offer_id: str, origin: str) -> str:
    """Create a Stripe Checkout Session for one offer and return the URL to send the visitor to."""
    cfg = _config()
    if not cfg.get("enabled"):
        raise PaymentError(403, "Online payments are switched off.")
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if _key_mode() == "none":
        raise PaymentError(503, "Payments are switched on, but no Stripe key is set in backend/.env.")
    offer = next((o for o in cfg.get("offers", []) if o["id"] == offer_id), None)
    if offer is None:
        raise PaymentError(404, "That offer is not available for online payment.")
    if not _allowed_origin(origin):
        raise PaymentError(400, "Checkout must start from this site.")

    form = {
        "mode": "payment",
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": cfg.get("currency", "usd"),
        "line_items[0][price_data][unit_amount]": str(offer["amount_cents"]),
        "line_items[0][price_data][product_data][name]": offer["name"],
        "success_url": f"{origin}/?checkout=success",
        "cancel_url": f"{origin}/?checkout=cancelled#engage",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(STRIPE_CHECKOUT, data=form, auth=(key, ""))
    if r.status_code != 200:
        detail = r.json().get("error", {}).get("message", "Stripe refused the request.")
        raise PaymentError(502, f"Stripe: {detail}")
    return r.json()["url"]
