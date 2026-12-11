"""List the models currently active on your Groq account (check before setting GROQ_MODEL).

    python scripts/list_groq_models.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harvest_assistant import config  # noqa: E402

if not config.GROQ_API_KEY:
    sys.exit("Set GROQ_API_KEY in .env first.")
from groq import Groq  # noqa: E402

for m in sorted(Groq(api_key=config.GROQ_API_KEY).models.list().data, key=lambda m: m.id):
    print(m.id)
