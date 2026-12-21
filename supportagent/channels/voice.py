"""Voice channel adapter (transcript in, text out).

This repo does NOT include speech-to-text or text-to-speech. A voice deployment
would put an STT service in front (for example a local Whisper model) and a TTS
service behind. The adapter below accepts the transcript that STT produced, plus
its confidence, and treats low-confidence audio as a reason to ask the caller to
repeat, then to hand off, rather than guessing.
"""
from __future__ import annotations

from ..agent import SupportAgent

REPEAT_PROMPT = "Sorry, I didn't catch that. Could you say it again?"


class VoiceSession:
    def __init__(self, agent: SupportAgent, caller: str, min_stt_confidence: float = 0.6):
        self.agent, self.caller, self.min_conf = agent, caller, min_stt_confidence
        self.unclear = 0

    def on_transcript(self, transcript: str, stt_confidence: float) -> str | None:
        if stt_confidence < self.min_conf:
            self.unclear += 1
            if self.unclear >= 2:
                return self.agent.handle(self.caller, "talk to a person (audio unclear)", channel="voice")
            return REPEAT_PROMPT
        self.unclear = 0
        return self.agent.handle(self.caller, transcript, channel="voice")
