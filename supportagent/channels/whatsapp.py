"""WhatsApp Cloud API payload adapter.

`parse_webhook` reads the documented inbound webhook shape
(entry[].changes[].value.messages[]) and returns plain (from, text) pairs.
`build_text_message` returns the JSON body you would POST to
/{phone-number-id}/messages. Nothing here sends anything: demo mode prints the
outbound payload instead. Going live needs a Meta app, a business number and an
access token, which this repo does not include.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Inbound:
    sender: str
    text: str
    message_id: str


def parse_webhook(payload: dict) -> list[Inbound]:
    out: list[Inbound] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []) or []:
                if msg.get("type") == "text":
                    out.append(Inbound("+" + msg["from"].lstrip("+"), msg["text"]["body"], msg.get("id", "")))
                # images, audio, buttons etc. are ignored in this demo
    return out


def build_text_message(to: str, text: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to.lstrip("+"),
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }


def sample_payload(sender: str, text: str, message_id: str = "wamid.DEMO") -> dict:
    """Build an inbound payload in the webhook shape, for the simulator and tests."""
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "DEMO", "changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp",
            "messages": [{"from": sender.lstrip("+"), "id": message_id, "type": "text",
                          "text": {"body": text}}],
        }}]}],
    }


def verify_signature(raw_body: bytes, header_value: str | None, app_secret: str) -> bool:
    """Check Meta's X-Hub-Signature-256 header (HMAC-SHA256 of the raw body with the app secret)."""
    import hashlib
    import hmac

    if not header_value or not header_value.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header_value.split("=", 1)[1])
