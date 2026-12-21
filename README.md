# support-handoff-agent

A customer-support agent for WhatsApp-style chat (and a voice-transcript adapter) that answers routine questions from a knowledge base, looks up orders **only when the order number and phone number match**, and hands the conversation to a human queue when it should not keep talking.

Everything runs offline with the Python standard library. There are no API keys, no paid services and nothing is ever sent to a real phone: outbound WhatsApp messages are built as JSON and written to an outbox so you can inspect them.

## What it does

- **Answers FAQs** (delivery time, shipping cost, payment methods, returns, cancellation, support hours) from `data/kb.json` using keyword-overlap retrieval.
- **Order status lookup** against mock orders in `data/orders.json`. A wrong phone number gets the same reply as a missing order, so the bot never confirms someone else's order exists.
- **Human handoff** with an explicit reason code on every ticket:
  | Reason | Trigger |
  |---|---|
  | `asked_for_human` | "human", "agent", "real person", "manager", "insaan", ... |
  | `negative_sentiment` | strong negative words ("scam", "worst", "unacceptable", ...) |
  | `sensitive_topic` | health, legal or safety words ("allergic", "rash", "lawyer", "police", ...) |
  | `low_confidence_repeated` | two unanswerable messages in a row |
  | `order_lookup_failed_repeated` | two failed order lookups in a row |
- **Bot stays silent** while a conversation is waiting for or owned by a human, and the human sees every message the customer sent in the meantime.
- **Agent workflow**: claim a ticket (one agent per ticket), reply, hand back to the bot or close.
- **WhatsApp Cloud API adapter**: parses the inbound webhook shape, handles the `hub.verify_token` handshake, verifies `X-Hub-Signature-256` when `WHATSAPP_APP_SECRET` is set, and builds outbound message payloads.
- **Voice adapter**: takes a speech-to-text transcript plus its confidence; low-confidence audio gets "please repeat", then a handoff, instead of a guess.

## Run the demo

```bash
git clone https://github.com/adilhosayn/support-handoff-agent
cd support-handoff-agent
python -m supportagent.demo          # scripted conversation, no setup needed (Python 3.10+)
```

Output from a real run is in [`docs/demo-output.txt`](docs/demo-output.txt). An excerpt:

```text
[+923001234567] Where is my order DS-1001? my number is 03001234567
  bot -> Order DS-1001 is dispatched. Courier reference: TRK-55120.

[+923331112222] status of DS-1001 please, 03331112222
  bot -> I couldn't find an order matching that order number and phone number. ...

[+923009876543] my parcel smells like burnt plastic and I got a rash
  bot -> I'm passing you to a member of our team now. ...

[+923009876543] hello?? anyone
  (bot silent: conversation is with the human queue)

=== human agent console ===
ticket #1 [sensitive_topic] Reason: sensitive_topic. Channel: whatsapp. Customer turns: 1. ...
```

### Local server and agent console

```bash
python -m supportagent.server        # http://localhost:8000
curl -s localhost:8000/simulate -d '{"from":"+923001234567","text":"how much is shipping?"}'
curl -s localhost:8000/simulate -d '{"from":"+923001234567","text":"I want a real person"}'
curl -s localhost:8000/tickets/1/claim -d '{"agent":"sara"}'
curl -s localhost:8000/tickets/1/reply -d '{"agent":"sara","text":"Hi, Sara here."}'
curl -s localhost:8000/outbox        # payloads that would be sent
open http://localhost:8000/          # handoff queue with transcripts
```

### Optional: local LLM rewording

Replies are the knowledge-base text verbatim by default. If you run [Ollama](https://ollama.com) locally, `SUPPORT_AGENT_LLM=ollama` lets a local model reword the grounded answer (it is told to add no facts, and falls back to the KB text on any error). This is off in tests and demo mode.

## Tests

```bash
pip install pytest
python -m pytest -q      # 20 tests
```

The tests cover FAQ answers, the no-card-payments claim, order-lookup isolation, every handoff rule, bot silence during handoff, claim/reply/handback permissions, WhatsApp parsing and signature checks, the HTTP server end to end, HTML escaping in the console, and the voice adapter.

## Architecture

```mermaid
flowchart LR
    WA[WhatsApp webhook] -->|parse_webhook| AG
    SIM[/simulate or demo script/] --> AG
    VO[Voice: STT transcript + confidence] --> AG
    AG{SupportAgent} -->|policy rules| HQ[(Handoff queue)]
    AG -->|order no. + phone| OS[(Order store)]
    AG -->|keyword retrieval| KB[(FAQ knowledge base)]
    AG -->|reply| RW[ReplyWriter: template or local Ollama]
    RW --> OUT[Outbox: WhatsApp payloads, not sent]
    HQ --> CON[Agent console: claim, reply, hand back]
    CON --> OUT
```

```
supportagent/
  agent.py       conversation state machine (bot -> waiting_for_human -> human -> bot/closed), handoff tickets
  policy.py      handoff rules and reason codes
  kb.py          FAQ retrieval
  orders.py      order lookup that requires order number + phone to match
  llm.py         ReplyWriter protocol: TemplateWriter (default) and optional OllamaWriter
  channels/whatsapp.py   webhook parsing, outbound payloads, signature verification
  channels/voice.py      transcript adapter with low-confidence handling
  server.py      stdlib HTTP server and HTML handoff console
```

## Honest limits

- Retrieval is keyword overlap, not embeddings. It works for a seven-article FAQ and would need a real retriever for a large knowledge base.
- Handoff rules are word lists. They miss sarcasm and indirect complaints, and they will sometimes hand off when not needed; the design leans toward handing off.
- English and a few Roman Urdu words only.
- State is in memory. A restart loses conversations and tickets; production needs a database.
- No speech-to-text or text-to-speech is included. The voice adapter starts from a transcript.
- Nothing is sent to WhatsApp. Going live needs a Meta business app, a phone number and an access token, plus a sender that posts the outbox payloads.
- Order lookup trusts a typed phone number. Anyone who knows both a customer's order number and phone number could see its status; a production system should also check the WhatsApp sender number or send a one-time code.
- All data is fictional. This project has no real users and no production metrics.
