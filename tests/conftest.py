"""Shared pytest setup: a fixed 'today' and an in-memory DB make every run reproducible."""
import os
import sys
from pathlib import Path

os.environ.setdefault("HARVEST_TODAY", "2026-12-07")
os.environ["NLU_MODE"] = os.environ.get("TEST_NLU_MODE", "rules")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
