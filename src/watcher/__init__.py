"""GitHub Watch Agent: scheduled monitor that summarizes repo activity.

No human prompts: a scheduler polls GitHub for watched repos, a state store
deduplicates already-seen events, an LLM filter/summarizer decides what is
worth reporting, and notifiers deliver the digest.
"""

from .config import load_settings
from .pipeline import run_once

__all__ = ["load_settings", "run_once"]
