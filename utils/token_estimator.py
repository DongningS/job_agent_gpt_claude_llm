"""
token_estimator.py — Rough run-level token planning.

This intentionally avoids provider-specific tokenizers so it works offline.
Use it for budget planning, not billing reconciliation.
"""

from __future__ import annotations


def estimate_tokens(
    resume_text: str,
    jobs: list[dict],
    llm_match_limit: int,
    generation_limit: int,
    include_cover_letters: bool = True,
) -> dict:
    """Return a rough token estimate for this run."""
    selected_for_match = jobs[: max(0, min(llm_match_limit, len(jobs)))]
    selected_for_generation = jobs[: max(0, min(generation_limit, len(jobs)))]

    match_input = sum(_tokens(resume_text) + _tokens(_job_text(job)) + 650 for job in selected_for_match)
    match_output = 180 * len(selected_for_match)

    resume_input = sum(_tokens(resume_text) + _tokens(_job_text(job)) + 900 for job in selected_for_generation)
    resume_output = 900 * len(selected_for_generation)

    critique_input = sum(900 + _tokens(job.get("title", "")) + 500 for job in selected_for_generation)
    critique_output = 450 * len(selected_for_generation)

    improve_input = sum(900 + 450 + 650 for _ in selected_for_generation)
    improve_output = 900 * len(selected_for_generation)

    cover_input = 0
    cover_output = 0
    if include_cover_letters:
        cover_input = sum(_tokens(resume_text) + 900 + _tokens(_job_text(job)) + 650 for job in selected_for_generation)
        cover_output = 550 * len(selected_for_generation)

    input_tokens = match_input + resume_input + critique_input + improve_input + cover_input
    output_tokens = match_output + resume_output + critique_output + improve_output + cover_output

    return {
        "llm_match_jobs": len(selected_for_match),
        "generation_jobs": len(selected_for_generation),
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "total_tokens": int(input_tokens + output_tokens),
    }


def _tokens(text: object) -> int:
    # English text is often around 4 chars/token. Chinese can be closer to
    # 1-2 chars/token; using 3 keeps the estimate deliberately conservative.
    return max(1, int(len(str(text or "")) / 3))


def _job_text(job: dict) -> str:
    return "\n".join(
        str(job.get(key, ""))
        for key in ("title", "company", "location", "salary", "description")
    )
