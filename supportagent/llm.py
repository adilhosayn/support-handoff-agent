"""Optional reply-rewriting model.

Demo mode uses `TemplateWriter`, which returns the KB answer unchanged, so no
model, network or key is needed. `OllamaWriter` is an optional adapter for a
locally running Ollama server (free, runs on your machine). It is not used by the
tests and is off unless you set SUPPORT_AGENT_LLM=ollama.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Protocol


class ReplyWriter(Protocol):
    def write(self, customer_message: str, grounded_answer: str) -> str: ...


class TemplateWriter:
    def write(self, customer_message: str, grounded_answer: str) -> str:
        return grounded_answer


class OllamaWriter:
    def __init__(self, model: str = "llama3.2", url: str = "http://localhost:11434/api/generate"):
        self.model, self.url = model, url

    def write(self, customer_message: str, grounded_answer: str) -> str:
        prompt = (
            "Rewrite the ANSWER as a short, friendly WhatsApp reply to the CUSTOMER. "
            "Use only facts in the ANSWER. Do not add prices, dates or promises.\n"
            f"CUSTOMER: {customer_message}\nANSWER: {grounded_answer}\nREPLY:"
        )
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                text = json.loads(resp.read())["response"].strip()
            return text or grounded_answer
        except Exception:
            return grounded_answer  # fail closed to the grounded answer


def writer_from_env() -> ReplyWriter:
    return OllamaWriter() if os.getenv("SUPPORT_AGENT_LLM") == "ollama" else TemplateWriter()
