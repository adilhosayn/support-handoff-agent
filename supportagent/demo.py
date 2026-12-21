"""Scripted end-to-end demo: python -m supportagent.demo"""
import json

from .channels.whatsapp import build_text_message, parse_webhook, sample_payload
from .factory import demo_agent

SCRIPT = [
    ("+923001234567", "Hi, how much is shipping?"),
    ("+923001234567", "Do you take card payments?"),
    ("+923001234567", "Where is my order DS-1001? my number is 03001234567"),
    ("+923331112222", "status of DS-1001 please, 03331112222"),     # someone else's order -> not revealed
    ("+923009876543", "my parcel smells like burnt plastic and I got a rash"),
    ("+923009876543", "hello?? anyone"),                             # bot stays silent while waiting
]


def main() -> None:
    agent = demo_agent()
    for sender, text in SCRIPT:
        for msg in parse_webhook(sample_payload(sender, text)):
            print(f"\n[{msg.sender}] {msg.text}")
            reply = agent.handle(msg.sender, msg.text)
            if reply is None:
                print("  (bot silent: conversation is with the human queue)")
            else:
                print(f"  bot -> {reply}")
                print("  outbound payload (not sent):", json.dumps(build_text_message(msg.sender, reply))[:110], "...")

    print("\n=== human agent console ===")
    for t in agent.open_tickets():
        print(f"ticket #{t.id} [{t.reason.value}] {t.summary}")
        agent.claim(t.id, "sara")
        agent.human_reply(t.id, "sara", "Hi, I'm Sara from support. Sorry about this, please stop using it. "
                                        "Can you send a photo of the bottle?")
        agent.hand_back(t.id, "sara")
        print(f"  claimed by sara, replied, handed back. open tickets now: {len(agent.open_tickets())}")


if __name__ == "__main__":
    main()
