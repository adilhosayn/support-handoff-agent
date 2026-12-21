from pathlib import Path

from .agent import SupportAgent
from .kb import KnowledgeBase
from .llm import writer_from_env
from .orders import OrderStore

DATA = Path(__file__).resolve().parent.parent / "data"


def demo_agent() -> SupportAgent:
    return SupportAgent(KnowledgeBase.from_json(DATA / "kb.json"), OrderStore.from_json(DATA / "orders.json"),
                        writer=writer_from_env())
