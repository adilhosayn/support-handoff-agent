"""Conversation engine: bot answers from the KB, looks up orders safely, and hands
off to a human queue. Once a conversation is with a human the bot stays silent
until the human hands it back."""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from enum import Enum

from .kb import KnowledgeBase
from .llm import ReplyWriter, TemplateWriter
from .orders import OrderStore, extract_order_ref
from .policy import PolicyConfig, Reason, immediate_handoff_reason


class Mode(str, Enum):
    BOT = "bot"
    WAITING_FOR_HUMAN = "waiting_for_human"
    HUMAN = "human"
    CLOSED = "closed"


@dataclass
class Turn:
    role: str  # "customer" | "bot" | "human" | "system"
    text: str
    ts: float = field(default_factory=time.time)


@dataclass
class Conversation:
    id: str
    customer: str  # phone / channel user id
    channel: str = "whatsapp"
    mode: Mode = Mode.BOT
    turns: list[Turn] = field(default_factory=list)
    low_confidence_streak: int = 0
    failed_lookups: int = 0
    handoff_reason: Reason | None = None
    assigned_to: str | None = None


@dataclass
class HandoffTicket:
    id: int
    conversation_id: str
    reason: Reason
    summary: str
    created: float = field(default_factory=time.time)
    claimed_by: str | None = None
    resolved: bool = False


HANDOFF_MESSAGE = ("I'm passing you to a member of our team now. They can see this chat, "
                   "so you won't need to repeat yourself.")
FALLBACK_MESSAGE = ("I'm not sure I understood. You can ask about delivery, shipping cost, payment, "
                    "returns, or send your order number and phone number to check an order.")


class SupportAgent:
    def __init__(self, kb: KnowledgeBase, orders: OrderStore, writer: ReplyWriter | None = None,
                 config: PolicyConfig | None = None):
        self.kb, self.orders = kb, orders
        self.writer = writer or TemplateWriter()
        self.config = config or PolicyConfig()
        self.conversations: dict[str, Conversation] = {}
        self.queue: list[HandoffTicket] = []
        self._ticket_ids = itertools.count(1)

    # ---- customer side -------------------------------------------------
    def conversation_for(self, customer: str, channel: str = "whatsapp") -> Conversation:
        key = f"{channel}:{customer}"
        if key not in self.conversations or self.conversations[key].mode == Mode.CLOSED:
            self.conversations[key] = Conversation(id=key, customer=customer, channel=channel)
        return self.conversations[key]

    def handle(self, customer: str, text: str, channel: str = "whatsapp") -> str | None:
        """Process one inbound message. Returns the bot reply, or None when a human owns the chat."""
        convo = self.conversation_for(customer, channel)
        convo.turns.append(Turn("customer", text))
        if convo.mode in (Mode.WAITING_FOR_HUMAN, Mode.HUMAN):
            return None  # bot stays out of the way; the human sees the new turn in the transcript

        reason = immediate_handoff_reason(text)
        if reason:
            return self._handoff(convo, reason)

        order_no, phone = extract_order_ref(text)
        if order_no:
            return self._order_reply(convo, order_no, phone or customer)

        hits = self.kb.search(text)
        if hits and hits[0].score >= self.config.min_confidence:
            convo.low_confidence_streak = 0
            return self._say(convo, self.writer.write(text, hits[0].article.answer))

        convo.low_confidence_streak += 1
        if convo.low_confidence_streak >= self.config.max_low_confidence:
            return self._handoff(convo, Reason.LOW_CONFIDENCE_REPEATED)
        return self._say(convo, FALLBACK_MESSAGE)

    def _order_reply(self, convo: Conversation, order_no: str, phone: str) -> str:
        order = self.orders.lookup(order_no, phone)
        if order is None:
            convo.failed_lookups += 1
            if convo.failed_lookups >= self.config.max_failed_lookups:
                return self._handoff(convo, Reason.ORDER_LOOKUP_FAILED_REPEATED)
            return self._say(convo, "I couldn't find an order matching that order number and phone number. "
                                    "Please check both and send them again.")
        convo.failed_lookups = 0
        msg = f"Order {order.order_number} is {order.status}."
        if order.courier_ref:
            msg += f" Courier reference: {order.courier_ref}."
        return self._say(convo, msg)

    def _say(self, convo: Conversation, text: str) -> str:
        convo.turns.append(Turn("bot", text))
        return text

    def _handoff(self, convo: Conversation, reason: Reason) -> str:
        convo.mode = Mode.WAITING_FOR_HUMAN
        convo.handoff_reason = reason
        self.queue.append(HandoffTicket(next(self._ticket_ids), convo.id, reason, summarise(convo, reason)))
        return self._say(convo, HANDOFF_MESSAGE)

    # ---- human agent side ---------------------------------------------
    def open_tickets(self) -> list[HandoffTicket]:
        return [t for t in self.queue if not t.resolved]

    def claim(self, ticket_id: int, agent_name: str) -> HandoffTicket:
        ticket = self._ticket(ticket_id)
        if ticket.claimed_by and ticket.claimed_by != agent_name:
            raise PermissionError(f"ticket {ticket_id} already claimed by {ticket.claimed_by}")
        ticket.claimed_by = agent_name
        convo = self.conversations[ticket.conversation_id]
        convo.mode, convo.assigned_to = Mode.HUMAN, agent_name
        return ticket

    def human_reply(self, ticket_id: int, agent_name: str, text: str) -> str:
        ticket = self._ticket(ticket_id)
        if ticket.claimed_by != agent_name:
            raise PermissionError("claim the ticket before replying")
        self.conversations[ticket.conversation_id].turns.append(Turn("human", text))
        return text

    def hand_back(self, ticket_id: int, agent_name: str, close: bool = False) -> None:
        ticket = self._ticket(ticket_id)
        if ticket.claimed_by != agent_name:
            raise PermissionError("only the claiming agent can hand back")
        ticket.resolved = True
        convo = self.conversations[ticket.conversation_id]
        convo.mode = Mode.CLOSED if close else Mode.BOT
        convo.low_confidence_streak = convo.failed_lookups = 0
        convo.turns.append(Turn("system", "closed by agent" if close else "handed back to bot"))

    def _ticket(self, ticket_id: int) -> HandoffTicket:
        for t in self.queue:
            if t.id == ticket_id:
                return t
        raise KeyError(ticket_id)


def summarise(convo: Conversation, reason: Reason) -> str:
    """Deterministic handoff note so the human does not have to read the full chat first."""
    customer_msgs = [t.text for t in convo.turns if t.role == "customer"]
    last = customer_msgs[-1] if customer_msgs else ""
    return (f"Reason: {reason.value}. Channel: {convo.channel}. Customer turns: {len(customer_msgs)}. "
            f"Last message: \"{last[:160]}\"")
