"""Handoff policy: decides when the bot must stop and route to a person.

Rules are explicit and testable on purpose. Every handoff carries a reason code so
a human agent (and the evaluation tests) can see why it happened.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .text import tokens


class Reason(str, Enum):
    ASKED_FOR_HUMAN = "asked_for_human"
    NEGATIVE_SENTIMENT = "negative_sentiment"
    SENSITIVE_TOPIC = "sensitive_topic"
    LOW_CONFIDENCE_REPEATED = "low_confidence_repeated"
    ORDER_LOOKUP_FAILED_REPEATED = "order_lookup_failed_repeated"


HUMAN_PHRASES = ("human", "agent", "representative", "real person", "someone real", "talk to a person",
                 "speak to a person", "call me", "manager", "insaan", "banda")
NEGATIVE_WORDS = {"angry", "furious", "terrible", "worst", "scam", "fraud", "useless", "disgusting",
                  "ridiculous", "unacceptable", "cheated", "pathetic"}
SENSITIVE_WORDS = {"lawyer", "legal", "court", "police", "allergic", "allergy", "reaction", "rash",
                   "burn", "chargeback", "harass", "threat"}


@dataclass(frozen=True)
class PolicyConfig:
    min_confidence: float = 0.5   # below this, the bot does not trust its KB answer
    max_low_confidence: int = 2   # consecutive unanswered turns before handoff
    max_failed_lookups: int = 2


def immediate_handoff_reason(text: str) -> Reason | None:
    lowered = text.lower()
    words = set(tokens(text))
    if any(p in lowered for p in HUMAN_PHRASES):
        return Reason.ASKED_FOR_HUMAN
    if words & SENSITIVE_WORDS:
        return Reason.SENSITIVE_TOPIC
    # Two or more '!' plus a negative word, or any strong negative word on its own
    if words & NEGATIVE_WORDS:
        return Reason.NEGATIVE_SENTIMENT
    return None
