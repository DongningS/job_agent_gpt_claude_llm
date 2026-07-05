"""
preferences.py — Budget-aware search preferences.

Keeps user criteria in a plain JSON file so filtering can happen before
expensive LLM calls.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


DEFAULT_PREFERENCES: dict[str, Any] = {
    "target_titles": [],
    "locations": [],
    "remote_preference": "any",
    "min_salary_cad": 0,
    "score_threshold": 70,
    "salary_threshold_cad": 200_000,
    "max_jobs_for_llm_match": 8,
    "max_jobs_to_generate": 3,
    "must_have_keywords": [],
    "nice_to_have_keywords": [],
    "exclude_keywords": [],
    "exclude_companies": [],
    "weights": {
        "title": 20,
        "location": 15,
        "salary": 15,
        "keywords": 20,
        "llm": 30,
    },
}


def load_preferences(path: Optional[str] = None) -> dict[str, Any]:
    """Load preferences from JSON, falling back to conservative defaults."""
    prefs = _deep_copy(DEFAULT_PREFERENCES)
    if not path:
        return prefs

    pref_path = Path(path)
    if not pref_path.exists():
        raise FileNotFoundError(f"Preferences file not found: {pref_path}")

    with pref_path.open("r", encoding="utf-8") as handle:
        loaded = json.load(handle)

    if not isinstance(loaded, dict):
        raise ValueError("Preferences file must contain a JSON object.")

    return _merge_dicts(prefs, loaded)


def _merge_dicts(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _merge_dicts(base[key], value)
        else:
            base[key] = value
    return base


def _deep_copy(data: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(data))
