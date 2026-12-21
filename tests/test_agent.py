import pytest

from supportagent.agent import HANDOFF_MESSAGE, Mode
from supportagent.channels.voice import REPEAT_PROMPT, VoiceSession
from supportagent.channels.whatsapp import build_text_message, parse_webhook, sample_payload, verify_signature
from supportagent.factory import demo_agent
from supportagent.policy import Reason


@pytest.fixture
def agent():
    return demo_agent()


def test_answers_faq_from_kb(agent):
    assert "250" in agent.handle("+923001234567", "how much does shipping cost?")


def test_never_claims_card_payments(agent):
    reply = agent.handle("+923001234567", "can I pay by card?")
    assert "not available" in reply.lower()


def test_order_lookup_requires_matching_phone(agent):
    ok = agent.handle("+923001234567", "where is DS-1001, phone 03001234567")
    assert "dispatched" in ok
    leak = agent.handle("+923331112222", "where is DS-1001, phone 03331112222")
    assert "dispatched" not in leak and "TRK" not in leak


def test_repeated_failed_lookups_hand_off(agent):
    agent.handle("+923331112222", "DS-1001 03331112222")
    reply = agent.handle("+923331112222", "DS-1001 03331112222")
    assert reply == HANDOFF_MESSAGE
    assert agent.open_tickets()[0].reason == Reason.ORDER_LOOKUP_FAILED_REPEATED


@pytest.mark.parametrize("text,reason", [
    ("I want to talk to a real person", Reason.ASKED_FOR_HUMAN),
    ("this is a scam", Reason.NEGATIVE_SENTIMENT),
    ("I had an allergic reaction", Reason.SENSITIVE_TOPIC),
])
def test_immediate_handoff_rules(agent, text, reason):
    assert agent.handle("+920000000001", text) == HANDOFF_MESSAGE
    assert agent.open_tickets()[-1].reason == reason


def test_low_confidence_twice_hands_off(agent):
    first = agent.handle("+920000000002", "qwerty zxcv")
    assert first != HANDOFF_MESSAGE
    assert agent.handle("+920000000002", "asdf ghjk") == HANDOFF_MESSAGE
    assert agent.open_tickets()[-1].reason == Reason.LOW_CONFIDENCE_REPEATED


def test_bot_silent_while_human_owns_chat_and_resumes_after_handback(agent):
    agent.handle("+920000000003", "human please")
    assert agent.handle("+920000000003", "hello?") is None
    ticket = agent.open_tickets()[0]
    agent.claim(ticket.id, "sara")
    assert agent.handle("+920000000003", "still there?") is None
    agent.human_reply(ticket.id, "sara", "Hi, Sara here")
    agent.hand_back(ticket.id, "sara")
    convo = agent.conversations[ticket.conversation_id]
    assert convo.mode == Mode.BOT
    assert "250" in agent.handle("+920000000003", "shipping cost?")
    # the human saw every customer message, including those sent while waiting
    assert [t.text for t in convo.turns if t.role == "customer"][:3] == ["human please", "hello?", "still there?"]


def test_only_claiming_agent_can_reply_or_handback(agent):
    agent.handle("+920000000004", "manager now")
    tid = agent.open_tickets()[0].id
    with pytest.raises(PermissionError):
        agent.human_reply(tid, "sara", "hi")
    agent.claim(tid, "sara")
    with pytest.raises(PermissionError):
        agent.claim(tid, "omar")
    with pytest.raises(PermissionError):
        agent.hand_back(tid, "omar")


def test_handoff_summary_has_reason_and_last_message(agent):
    agent.handle("+920000000005", "worst service ever")
    summary = agent.open_tickets()[0].summary
    assert "negative_sentiment" in summary and "worst service ever" in summary


def test_whatsapp_round_trip():
    msgs = parse_webhook(sample_payload("+923001234567", "hi"))
    assert msgs[0].sender == "+923001234567" and msgs[0].text == "hi"
    out = build_text_message("+923001234567", "hello")
    assert out["to"] == "923001234567" and out["text"]["body"] == "hello"


def test_whatsapp_ignores_non_text_and_status_events():
    payload = {"entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]}
    assert parse_webhook(payload) == []
    payload = sample_payload("+92300", "x")
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["type"] = "image"
    assert parse_webhook(payload) == []


def test_signature_verification():
    import hashlib
    import hmac
    body = b'{"a":1}'
    sig = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert verify_signature(body, sig, "secret")
    assert not verify_signature(body, sig, "other")
    assert not verify_signature(body, None, "secret")


def test_voice_low_confidence_asks_to_repeat_then_hands_off(agent):
    call = VoiceSession(agent, "+920000000006")
    assert call.on_transcript("mumble", 0.3) == REPEAT_PROMPT
    assert call.on_transcript("mumble", 0.2) == HANDOFF_MESSAGE
    assert agent.open_tickets()[-1].conversation_id.startswith("voice:")


def test_voice_clear_transcript_answers(agent):
    call = VoiceSession(agent, "+920000000007")
    assert "250" in call.on_transcript("how much is shipping", 0.95)
