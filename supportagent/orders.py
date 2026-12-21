"""Mock order lookup tool.

An order is only revealed when BOTH the order number and the phone number on the
order match. This mirrors the rule a real store needs so one customer can never
read another customer's order by guessing order numbers.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ORDER_RE = re.compile(r"\b([A-Z]{2}-\d{3,6})\b", re.I)
PHONE_RE = re.compile(r"(\+?\d[\d\s-]{8,14}\d)")


def normalise_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0") and len(digits) == 11:  # local PK format 03xx...
        digits = "92" + digits[1:]
    return "+" + digits


@dataclass(frozen=True)
class Order:
    order_number: str
    phone: str
    status: str
    courier_ref: str | None
    total: int


class OrderStore:
    def __init__(self, orders: list[Order]):
        self._by_number = {o.order_number.upper(): o for o in orders}

    @classmethod
    def from_json(cls, path: str | Path) -> "OrderStore":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([Order(**r) for r in raw])

    def lookup(self, order_number: str, phone: str) -> Order | None:
        order = self._by_number.get(order_number.upper())
        if order is None:
            return None
        if normalise_phone(order.phone) != normalise_phone(phone):
            return None  # same answer as "not found": do not confirm the order exists
        return order


def extract_order_ref(text: str) -> tuple[str | None, str | None]:
    order = ORDER_RE.search(text)
    phone = PHONE_RE.search(text)
    return (order.group(1).upper() if order else None, phone.group(1) if phone else None)
