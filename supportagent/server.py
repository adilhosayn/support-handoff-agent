"""Local web server (stdlib only): python -m supportagent.server  ->  http://localhost:8000

Endpoints
  GET  /                      agent console (HTML): open handoff tickets + transcripts
  POST /simulate              {"from": "+92...", "text": "..."}  -> bot reply (demo chat)
  GET  /webhook/whatsapp      Meta verification handshake (hub.verify_token)
  POST /webhook/whatsapp      inbound WhatsApp webhook; replies are logged, not sent
  POST /tickets/<id>/claim    {"agent": "sara"}
  POST /tickets/<id>/reply    {"agent": "sara", "text": "..."}
  POST /tickets/<id>/handback {"agent": "sara", "close": false}

If WHATSAPP_APP_SECRET is set, POST /webhook/whatsapp rejects requests without a valid
X-Hub-Signature-256. In demo mode (unset) signatures are not checked, so do not expose
the demo server to the internet.
"""
from __future__ import annotations

import html
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .channels.whatsapp import build_text_message, parse_webhook, verify_signature
from .factory import demo_agent

AGENT = demo_agent()
OUTBOX: list[dict] = []  # outbound payloads that would be sent in production
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "demo-verify-token")


def render_console() -> str:
    rows = []
    for t in AGENT.queue:
        convo = AGENT.conversations[t.conversation_id]
        transcript = "".join(f"<li><b>{html.escape(x.role)}</b>: {html.escape(x.text)}</li>" for x in convo.turns)
        state = "resolved" if t.resolved else (f"claimed by {html.escape(t.claimed_by)}" if t.claimed_by else "open")
        rows.append(f"<section><h3>Ticket #{t.id} · {t.reason.value} · {state}</h3>"
                    f"<p>{html.escape(t.summary)}</p><ul>{transcript}</ul></section>")
    body = "".join(rows) or "<p>No handoffs yet. POST to /simulate to chat with the bot.</p>"
    return f"<!doctype html><title>Handoff console</title><h1>Human handoff queue</h1>{body}"


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, obj) -> None:
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        if url.path == "/":
            data = render_console().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(data)
        elif url.path == "/webhook/whatsapp":
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == VERIFY_TOKEN:
                data = q.get("hub.challenge", "").encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)
            else:
                self._json(403, {"error": "verification failed"})
        elif url.path == "/outbox":
            self._json(200, OUTBOX)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        raw = self._body()
        path = urlparse(self.path).path
        try:
            if path == "/webhook/whatsapp":
                secret = os.getenv("WHATSAPP_APP_SECRET")
                if secret and not verify_signature(raw, self.headers.get("X-Hub-Signature-256"), secret):
                    return self._json(401, {"error": "bad signature"})
                for msg in parse_webhook(json.loads(raw or b"{}")):
                    reply = AGENT.handle(msg.sender, msg.text)
                    if reply:
                        OUTBOX.append(build_text_message(msg.sender, reply))
                return self._json(200, {"ok": True})
            body = json.loads(raw or b"{}")
            if path == "/simulate":
                return self._json(200, {"reply": AGENT.handle(body["from"], body["text"])})
            m = re.fullmatch(r"/tickets/(\d+)/(claim|reply|handback)", path)
            if m:
                tid, action = int(m.group(1)), m.group(2)
                if action == "claim":
                    AGENT.claim(tid, body["agent"])
                elif action == "reply":
                    text = AGENT.human_reply(tid, body["agent"], body["text"])
                    convo = AGENT.conversations[AGENT._ticket(tid).conversation_id]
                    OUTBOX.append(build_text_message(convo.customer, text))
                else:
                    AGENT.hand_back(tid, body["agent"], bool(body.get("close")))
                return self._json(200, {"ok": True})
            return self._json(404, {"error": "not found"})
        except PermissionError as e:
            return self._json(409, {"error": str(e)})
        except (KeyError, ValueError) as e:
            return self._json(400, {"error": f"bad request: {e}"})


def main() -> None:
    port = int(os.getenv("PORT", "8000"))
    print(f"Support agent demo on http://localhost:{port}  (replies go to /outbox, nothing is sent)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
