"""Command-line chat interface.

Owner: Member 4.

    python -m harvest_assistant.cli                 # new session
    python -m harvest_assistant.cli --session ab12  # resume a saved session
    python -m harvest_assistant.cli --nlu rules     # force rule-based NLU

In-chat commands: /state  /history  /quit
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from harvest_assistant import config
from harvest_assistant.app.assistant import HarvestAssistant


def _plain(md: str) -> str:
    """Light Markdown -> terminal text."""
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", md)
    t = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"\1", t)
    return t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Harvest Crew Planning Assistant (CLI)")
    ap.add_argument("--session", help="session id to resume")
    ap.add_argument("--nlu", choices=["rules", "llm", "hybrid"], default=None, help="NLU mode (default from .env)")
    args = ap.parse_args(argv)

    bot = HarvestAssistant(nlu_mode=args.nlu)
    state = bot.start(args.session)
    print(f"[session {state.session_id} | NLU: {bot.nlu.name} | model: {config.GROQ_MODEL if bot.nlu.llm else '-'}]")
    print("Type /state to see the current task state, /quit to exit.\n")
    print("Assistant:", _plain(bot.greeting()), "\n")
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        cmd = text.strip().lower()
        if cmd in ("/quit", "/exit"):
            break
        if cmd == "/state":
            print(json.dumps(bot.store.load(state.session_id).summary(), indent=2, default=str), "\n")
            continue
        if cmd == "/history":
            for t in bot.store.turns(state.session_id):
                print(f"#{t['turn_no']} [{t['intent']}/{t['nlu_source']}] {t['user_text']}  ({t['total_latency_ms']:.0f} ms)")
            print()
            continue
        reply = bot.handle(state.session_id, text)
        print("\nAssistant:", _plain(reply.text), "\n")
    print(f"Session saved. Resume with: python -m harvest_assistant.cli --session {state.session_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
