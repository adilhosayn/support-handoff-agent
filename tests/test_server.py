import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from supportagent import server
from supportagent.channels.whatsapp import sample_payload


@pytest.fixture
def base_url(monkeypatch):
    monkeypatch.setattr(server, "AGENT", server.demo_agent())
    monkeypatch.setattr(server, "OUTBOX", [])
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def post(url, obj, headers=None):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req) as r:
        return r.status, json.loads(r.read())


def test_webhook_to_outbox_and_handoff_flow(base_url):
    post(base_url + "/webhook/whatsapp", sample_payload("+923001234567", "shipping cost?"))
    post(base_url + "/webhook/whatsapp", sample_payload("+923001234567", "I need a human"))
    outbox = json.loads(urllib.request.urlopen(base_url + "/outbox").read())
    assert "250" in outbox[0]["text"]["body"]
    assert "team" in outbox[1]["text"]["body"]
    post(base_url + "/tickets/1/claim", {"agent": "sara"})
    post(base_url + "/tickets/1/reply", {"agent": "sara", "text": "Hi, Sara here"})
    assert "Ticket #1" in urllib.request.urlopen(base_url + "/").read().decode()


def test_verify_handshake(base_url):
    ok = urllib.request.urlopen(base_url + "/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=demo-verify-token&hub.challenge=42")
    assert ok.read() == b"42"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base_url + "/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42")


def test_signature_required_when_secret_set(base_url, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    with pytest.raises(urllib.error.HTTPError) as e:
        post(base_url + "/webhook/whatsapp", sample_payload("+92300", "hi"))
    assert e.value.code == 401


def test_console_escapes_customer_text(base_url):
    post(base_url + "/simulate", {"from": "+92301", "text": "<script>alert(1)</script> human"})
    page = urllib.request.urlopen(base_url + "/").read().decode()
    assert "<script>alert" not in page and "&lt;script&gt;" in page
