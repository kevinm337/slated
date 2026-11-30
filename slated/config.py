"""Settings shared by every layer."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "slated.db"
STATE_PATH = ROOT / "data" / "state.json"
TIMELINE_PATH = ROOT / "web" / "public" / "data" / "timeline.json"
SOURCES_PATH = ROOT / "sources.json"
CACHE_DIR = ROOT / ".cache"
LABELS_PATH = ROOT / "tests" / "labeled_events.json"
WEB_DIST = ROOT / "web" / "dist" / "web" / "browser"

USER_AGENT = "SlatedBot/1.0"
MAX_YEAR = 2100
PIPELINE_VERSION = "5"  # raise it to make the change detector re-read every page

DEFAULT_MODEL = "claude-haiku-5-5"
# These answer a forced tool call with HTTP 400, so they get "auto" plus an instruction.
NO_FORCED_TOOL = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1",
                  "claude-fable-5-2", "claude-mythos-5-1", "claude-mythos-5-2")
# model: (prompt-size limit, $ in per million, $ out per million) tiers
PRICES = {"claude-haiku-5-5": [(100_000, 0.10, 0.50), (None, 0.50, 2.50)]}
WEB_SEARCH_PRICE = 0.01  # dollars per search; assumed, not checked

EMBEDDING_MODEL = "minishlab/potion-base-8M"
SIMILAR = 0.60  # nominates a match; a model or a person must confirm it


def model():
    return os.environ.get("TIMELINE_MODEL") or DEFAULT_MODEL


def max_run_usd():
    return float(os.environ.get("SLATED_MAX_RUN_USD") or 0.25)


def load_sources(enabled_only=True):
    sources = json.loads(SOURCES_PATH.read_text())
    return [s for s in sources if s["enabled"] or not enabled_only]
