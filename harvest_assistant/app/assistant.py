"""Application facade: one call per user turn, used by both the CLI and Streamlit.

Owner: Member 4.

    load state -> DialogueManager.handle() -> save state -> log turn metadata

Every unexpected exception becomes a polite reply and is logged, so the
interface never crashes mid-conversation.
"""
from __future__ import annotations

import logging
import time
import traceback
from dataclasses import dataclass
from typing import Optional

from harvest_assistant import config
from harvest_assistant.app.logging_setup import setup_logging
from harvest_assistant.app.store import SessionStore
from harvest_assistant.dialogue.manager import DialogueManager, TurnOutput
from harvest_assistant.dialogue.state import DialogueState
from harvest_assistant.nlu.hybrid import HybridNLU

log = logging.getLogger(__name__)


@dataclass
class Reply:
    text: str
    state: DialogueState
    output: Optional[TurnOutput]
    latency_ms: float


class HarvestAssistant:
    def __init__(self, store: Optional[SessionStore] = None, nlu: Optional[HybridNLU] = None,
                 nlu_mode: Optional[str] = None):
        setup_logging()
        self.store = store or SessionStore()
        self.nlu = nlu or HybridNLU(mode=nlu_mode)
        self.manager = DialogueManager(self.nlu)
        log.info("HarvestAssistant ready (nlu=%s, model=%s)", self.nlu.name, config.GROQ_MODEL)

    def start(self, session_id: Optional[str] = None) -> DialogueState:
        return self.store.load_or_create(session_id)

    def greeting(self) -> str:
        return (
            "Hi! I'm the **Harvest Crew Planning Assistant**. Tell me the crop, field area, and either your "
            "deadline or how many workers you have, e.g. *'30 acres of wheat in 5 days'*."
        )

    def handle(self, session_id: str, text: str) -> Reply:
        t0 = time.perf_counter()
        state = self.store.load_or_create(session_id)
        output: Optional[TurnOutput] = None
        error = None
        try:
            output = self.manager.handle(state, text)
            reply_text = output.reply
        except Exception as e:  # last-resort guard: never crash the UI
            error = f"{type(e).__name__}: {e}"
            log.error("Unhandled error in turn: %s\n%s", error, traceback.format_exc())
            reply_text = ("Sorry, something went wrong while processing that message. Your plan is unchanged. "
                          "Please try rephrasing.")
        total_ms = (time.perf_counter() - t0) * 1000
        self.store.save(state)
        nlu = output.nlu if output else None
        self.store.log_turn(
            session_id=state.session_id,
            turn_no=state.turn_count,
            user_text=text,
            bot_text=reply_text,
            intent=nlu.intent if nlu else None,
            nlu_source=nlu.source if nlu else None,
            events=output.events if output else ["exception"],
            plan_version=state.plan_version,
            nlu_latency_ms=round(nlu.latency_ms, 2) if nlu else None,
            total_latency_ms=round(total_ms, 2),
            prompt_tokens=nlu.prompt_tokens if nlu else 0,
            completion_tokens=nlu.completion_tokens if nlu else 0,
            error=error or (nlu.error if nlu else None),
        )
        log.info("session=%s turn=%s intent=%s source=%s events=%s %.0fms",
                 state.session_id, state.turn_count, nlu.intent if nlu else None,
                 nlu.source if nlu else None, output.events if output else None, total_ms)
        return Reply(reply_text, state, output, total_ms)
