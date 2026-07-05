"""
main.py — Job Search & Resume Optimisation Agent
================================================
Orchestrates the full pipeline:
1. Load resume
2. Fetch jobs  ← now supports --source mock | jobspy | jsearch | llm_careers
3. Match & score jobs (Agent 1)
4. Filter jobs
5. Generate tailored resumes (Agent 2)
6. Evaluate & improve resumes (Agent 3)
7. Save outputs

Run:
  python main.py
  python main.py --query "machine learning engineer" --location "Toronto"
  python main.py --source jobspy
  python main.py --source jsearch
  python main.py --source llm_careers
  python main.py --dry-run   # score jobs only, skip LLM resume writing
"""

# Load environment variables from .env file automatically if python-dotenv is installed.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os
import json
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── Agent & utility imports ───────────────────────────────────────────────────
from utils.resume_loader import load_resume
from utils.job_fetcher import fetch_jobs
from utils.preferences import load_preferences
from utils.token_estimator import estimate_tokens
from agents.matcher import match_all_jobs
from agents.generator import generate_tailored_resume
from agents.evaluator import evaluate_and_improve
from agents.cover_letter import generate_cover_letter

# ── Config ────────────────────────────────────────────────────────────────────
SCORE_THRESHOLD  = 70        # minimum match score to keep a job
SALARY_THRESHOLD = 200_000   # CAD: keep job even if score is low
OUTPUTS_DIR      = Path("outputs")

# ── Pipeline ──────────────────────────────────────────────────────────────────
def run(
    query: str,
    location: str,
    resume_path: str,
    source: str = "mock",       # ← NEW
    max_results: int = 20,      # ← NEW
    dry_run: bool = False,
    preferences_path: Optional[str] = None,
    llm_match_limit: Optional[int] = None,
    generate_limit: Optional[int] = None,
    include_cover_letters: bool = True,
    use_cache: bool = True,
):
    start = datetime.now()
    print(f"\n{'='*60}")
    print(f" JOB SEARCH AGENT — started {start.strftime('%H:%M:%S')}")
    print(f" Source: {source}")
    print(f"{'='*60}\n")

    preferences = load_preferences(preferences_path)
    effective_llm_limit = (
        llm_match_limit
        if llm_match_limit is not None
        else int(preferences.get("max_jobs_for_llm_match", 8))
    )
    effective_generate_limit = (
        generate_limit
        if generate_limit is not None
        else int(preferences.get("max_jobs_to_generate", 3))
    )
    score_threshold = int(preferences.get("score_threshold", SCORE_THRESHOLD))
    salary_threshold = int(preferences.get("salary_threshold_cad", SALARY_THRESHOLD))

    # ── 1. Load resume ─────────────────────────────────────────────────────────
    print("STEP 1 — Loading resume...")
    resume_text = load_resume(resume_path)
    print(f"  ✓ Resume loaded ({len(resume_text)} chars)\n")

    # ── 2. Fetch jobs ──────────────────────────────────────────────────────────
    print("STEP 2 — Fetching jobs...")
    jobs = fetch_jobs(
        query=query,
        location=location,
        source=source,          # ← NEW
        resume_text=resume_text,  # ← needed by llm_careers
        max_results=max_results,  # ← NEW
    )
    print(f"  ✓ {len(jobs)} jobs fetched\n")

    token_estimate = estimate_tokens(
        resume_text=resume_text,
        jobs=jobs,
        llm_match_limit=effective_llm_limit,
        generation_limit=0 if dry_run else effective_generate_limit,
        include_cover_letters=include_cover_letters and not dry_run,
    )
    _print_token_estimate(token_estimate, dry_run)

    # ── 3. Match jobs (Agent 1) ────────────────────────────────────────────────
    print("STEP 3 — Matching jobs (Agent 1)...")
    scored_jobs = match_all_jobs(
        resume_text,
        jobs,
        preferences=preferences,
        llm_limit=effective_llm_limit,
        use_cache=use_cache,
    )
    print(f"  ✓ All jobs scored\n")
    _print_scores(scored_jobs, score_threshold, salary_threshold)

    # ── 4. Filter jobs ─────────────────────────────────────────────────────────
    print("STEP 4 — Filtering jobs...")
    selected_jobs = [
        job for job in scored_jobs
        if job["match_score"] >= score_threshold
        or job.get("salary_cad", 0) >= salary_threshold
    ]
    print(f"  ✓ {len(selected_jobs)} / {len(scored_jobs)} jobs selected "
          f"(score ≥ {score_threshold} OR salary ≥ CAD {salary_threshold:,})\n")

    if not selected_jobs:
        print("  ⚠ No jobs passed the filter. "
              "Try lowering score_threshold in your preferences file or improving the resume.")
        return

    # ── 5–6. Generate & Evaluate resumes ──────────────────────────────────────
    if dry_run:
        print("  [dry-run] Skipping resume generation. Remove --dry-run to write resumes.\n")
        return

    selected_jobs = selected_jobs[:effective_generate_limit]
    print(f"  ✓ Generating application packets for top {len(selected_jobs)} job(s)\n")

    for i, job in enumerate(selected_jobs, 1):
        print(f"\n{'─'*60}")
        print(f"  JOB {i}/{len(selected_jobs)}: {job['title']} @ {job['company']}")
        print(f"  Score: {job['match_score']}/100 | Salary: {job['salary'] or 'N/A'}")
        print(f"{'─'*60}")

        # ── Checkpoint: skip already-processed jobs ────────────────────────────
        folder_name = _safe_name(f"{job['company']}_{job['title']}")
        folder = OUTPUTS_DIR / folder_name
        if (folder / "improved_resume.txt").exists():
            print("  ⏭ Already processed — skipping. Delete the folder to rerun.")
            continue

        # Agent 2 — tailored resume
        print("STEP 5 — Generating tailored resume (Agent 2)...")
        tailored = generate_tailored_resume(resume_text, job)
        print("  ✓ Tailored resume generated")

        # Agent 3 — evaluate and improve
        print("STEP 6 — Evaluating & improving resume (Agent 3)...")
        critique, improved = evaluate_and_improve(tailored, job)
        print("  ✓ Resume improved")

        cover_letter = ""
        if include_cover_letters:
            print("STEP 7 — Generating cover letter...")
            cover_letter = generate_cover_letter(resume_text, improved, job)
            print("  ✓ Cover letter generated")

        # Save outputs
        print("STEP 8 — Saving outputs...")
        _save_outputs(job, tailored, critique, improved, cover_letter)
        print("  ✓ Files saved")

    # ── Summary ────────────────────────────────────────────────────────────────
    elapsed = (datetime.now() - start).seconds
    print(f"\n{'='*60}")
    print(f"  DONE — processed {len(selected_jobs)} jobs in {elapsed}s")
    print(f"  Results saved to: {OUTPUTS_DIR.resolve()}")
    print(f"{'='*60}\n")


# ── Output writer ─────────────────────────────────────────────────────────────
def _save_outputs(job: dict, tailored: str, critique: str, improved: str, cover_letter: str = ""):
    """Create a folder per job and write three output files."""
    folder_name = _safe_name(f"{job['company']}_{job['title']}")
    folder = OUTPUTS_DIR / folder_name
    folder.mkdir(parents=True, exist_ok=True)

    job_info = {
        "title":          job["title"],
        "company":        job["company"],
        "location":       job["location"],
        "salary":         job["salary"],
        "url":            job["url"],
        "match_score":    job["match_score"],
        "rule_score":     job.get("rule_score"),
        "rule_breakdown": job.get("rule_breakdown"),
        "llm_scored":     job.get("llm_scored", False),
        "cache_hit":      job.get("cache_hit", False),
        "missing_skills": job["missing_skills"],
        "reasoning":      job["reasoning"],
        "application_status": "ready_to_review",
    }
    (folder / "job_info.json").write_text(
        json.dumps(job_info, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "tailored_resume.txt").write_text(tailored, encoding="utf-8")

    improved_with_critique = (
        "=" * 60 + "\nCRITIQUE\n" + "=" * 60 + "\n"
        + critique + "\n\n"
        + "=" * 60 + "\nIMPROVED RESUME\n" + "=" * 60 + "\n"
        + improved
    )
    (folder / "improved_resume.txt").write_text(
        improved_with_critique, encoding="utf-8"
    )
    if cover_letter:
        (folder / "cover_letter.txt").write_text(cover_letter, encoding="utf-8")
    print(f"  → {folder}/")


# ── Helpers ───────────────────────────────────────────────────────────────────
def _safe_name(text: str, max_len: int = 60) -> str:
    import re
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s]+", "_", text)
    return text[:max_len].strip("_")


def _print_scores(scored_jobs: list, score_threshold: int, salary_threshold: int):
    print(f"  {'TITLE':<40} {'COMPANY':<20} {'SCORE':>6} {'RULE':>6} {'LLM':>5} {'SALARY'}")
    print(f"  {'─'*40} {'─'*20} {'─'*6} {'─'*6} {'─'*5} {'─'*25}")
    for job in scored_jobs:
        flag = " ✓" if (
            job["match_score"] >= score_threshold
            or job.get("salary_cad", 0) >= salary_threshold
        ) else ""
        llm_status = "yes" if job.get("llm_scored") else "no"
        if job.get("cache_hit"):
            llm_status = "cache"
        print(
            f"  {job['title'][:40]:<40} "
            f"{job['company'][:20]:<20} "
            f"{job['match_score']:>5}%"
            f"  {job.get('rule_score', 0):>5}%"
            f"  {llm_status:>5}"
            f"  {job['salary'] or 'N/A'}"
            f"{flag}"
        )
    print()


def _print_token_estimate(estimate: dict, dry_run: bool):
    print("BUDGET ESTIMATE — rough tokens for this run")
    print(f"  LLM-scored jobs:       {estimate['llm_match_jobs']}")
    print(f"  Generated job packets: {0 if dry_run else estimate['generation_jobs']}")
    print(f"  Input tokens:          ~{estimate['input_tokens']:,}")
    print(f"  Output tokens:         ~{estimate['output_tokens']:,}")
    print(f"  Total tokens:          ~{estimate['total_tokens']:,}")
    print("  Note: actual usage varies by model, resume length, and job description length.\n")


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Job Search Agent")

    parser.add_argument(
        "--query", default="software engineer",
        help="Job search keyword (default: 'software engineer')",
    )
    parser.add_argument(
        "--location", default="Canada",
        help="Job location (default: 'Canada')",
    )
    parser.add_argument(
        "--resume", default="resume.docx",
        help="Path to your resume .docx file (default: resume.docx)",
    )
    # ── NEW ──────────────────────────────────────────────────────────────────
    parser.add_argument(
        "--source",
        default="mock",
        choices=["mock", "jobspy", "jsearch", "llm_careers"],
        help=(
            "Job data source (default: mock):\n"
            "  mock        — hardcoded sample jobs, no internet needed\n"
            "  jobspy      — scrapes Indeed/LinkedIn/Glassdoor (free, no key)\n"
            "  jsearch     — RapidAPI aggregator (set RAPIDAPI_KEY in .env)\n"
            "  llm_careers — AI picks companies from your resume, scrapes their pages"
        ),
    )
    parser.add_argument(
        "--max-results", type=int, default=20,
        help="Maximum number of jobs to fetch (default: 20)",
    )
    # ─────────────────────────────────────────────────────────────────────────
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Score jobs but skip resume generation (no LLM writing calls)",
    )
    parser.add_argument(
        "--preferences",
        help="Optional JSON file with target titles, locations, salary, and budget limits",
    )
    parser.add_argument(
        "--llm-match-limit", type=int,
        help="Maximum jobs to score with the LLM after rule-based prefiltering",
    )
    parser.add_argument(
        "--generate-limit", type=int,
        help="Maximum selected jobs to generate resume/cover-letter packets for",
    )
    parser.add_argument(
        "--no-cover-letter", action="store_true",
        help="Skip cover-letter generation to save tokens",
    )
    parser.add_argument(
        "--no-cache", action="store_true",
        help="Disable cached LLM match scores",
    )

    args = parser.parse_args()

    run(
        query=args.query,
        location=args.location,
        resume_path=args.resume,
        source=args.source,
        max_results=args.max_results,
        dry_run=args.dry_run,
        preferences_path=args.preferences,
        llm_match_limit=args.llm_match_limit,
        generate_limit=args.generate_limit,
        include_cover_letters=not args.no_cover_letter,
        use_cache=not args.no_cache,
    )
