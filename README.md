# Autonomous Job Search & Resume Optimisation Agent

A fully autonomous Python agent that:
1. Reads your resume
2. Fetches job listings
3. Applies budget-aware rule filters before expensive LLM calls
4. Scores shortlisted jobs for fit (Agent 1 — Matcher)
5. Generates a tailored resume per selected job (Agent 2 — Generator)
6. Critiques and improves each resume (Agent 3 — Evaluator)
7. Generates an optional targeted cover letter
8. Saves application packets to `/outputs/`

---

## Project Structure

```
job_agent/
├── main.py                  ← Entry point / orchestrator
├── agents/
│   ├── matcher.py           ← Agent 1: scores jobs vs. resume
│   ├── generator.py         ← Agent 2: writes tailored resume
│   ├── evaluator.py         ← Agent 3: critiques and improves
│   └── cover_letter.py      ← Agent 4: writes targeted cover letters
├── utils/
│   ├── llm.py               ← Unified OpenAI / Anthropic wrapper
│   ├── resume_loader.py     ← Extracts text from resume.docx
│   ├── job_fetcher.py       ← Mock jobs + JobSpy/JSearch/career pages
│   ├── preferences.py       ← Budget-aware search preferences
│   └── token_estimator.py   ← Rough run-level token estimate
├── outputs/                 ← Generated results go here
├── preferences.example.json ← Search matrix / budget controls
├── requirements.txt
└── .env.example
```

---

## Step-by-Step Setup

### 1 — Clone / download the project

```bash
git clone <repo-url>
cd job_agent
```

### 2 — Create a virtual environment (recommended)

```bash
python -m venv venv
source venv/bin/activate        # Mac / Linux
venv\Scripts\activate.bat       # Windows
```

### 3 — Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** You only need `openai` OR `anthropic` depending on which provider you use.
> Both are listed in requirements.txt for convenience.

### 4 — Set your API key

**Option A — environment variables (recommended):**

```bash
# Mac / Linux
export LLM_PROVIDER=openai
export OPENAI_API_KEY=sk-...

# OR use Anthropic
export LLM_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...
```

```powershell
# Windows PowerShell
$env:LLM_PROVIDER="openai"
$env:OPENAI_API_KEY="sk-..."
```

**Option B — .env file:**

```bash
cp .env.example .env
# Edit .env with your keys
```

Then add this line at the top of `main.py`:
```python
from dotenv import load_dotenv; load_dotenv()
```
And install: `pip install python-dotenv`

### 5 — Add your resume

Place your resume in the project root:
```
job_agent/
└── resume.docx    ← your resume here
```

### 6 — Run the agent

```bash
# Default (uses mock jobs, searches "software engineer" in Canada)
python main.py

# Custom query
python main.py --query "machine learning engineer" --location "Toronto"

# Custom resume path
python main.py --resume /path/to/my_resume.docx

# Shanghai search with budget controls
python main.py \
  --query "backend engineer" \
  --location "Shanghai" \
  --source jobspy \
  --preferences preferences.example.json \
  --max-results 30 \
  --llm-match-limit 8 \
  --generate-limit 3

# Cheapest useful run: score only, no resume/cover-letter writing
python main.py --query "backend engineer" --location "Shanghai" --source jobspy --dry-run
```

---

## Output

For each selected job, you'll find a folder in `outputs/`:

```
outputs/
└── Shopify_Senior_Software_Engineer_Backend/
    ├── job_info.json          ← match score, missing skills, reasoning
    ├── tailored_resume.txt    ← resume rewritten for this job
    ├── improved_resume.txt    ← critique + final improved version
    └── cover_letter.txt       ← targeted cover letter, if enabled
```

---

## Budget Controls

The agent now uses a cheaper two-stage process:

1. Rule-based filtering scores every fetched job for title, location, salary,
   and keywords.
2. Only the top jobs are sent to the LLM for deeper resume matching.
3. Only the best selected jobs get tailored resumes and cover letters.

Use `preferences.example.json` to tune your matrix:

```json
{
  "locations": ["Shanghai", "Remote"],
  "target_titles": ["backend engineer", "software engineer"],
  "min_salary_cad": 0,
  "score_threshold": 70,
  "max_jobs_for_llm_match": 8,
  "max_jobs_to_generate": 3
}
```

Useful flags:

```bash
--llm-match-limit 8      # LLM-score only the top 8 rule-filtered jobs
--generate-limit 3       # write application packets for only top 3 jobs
--no-cover-letter        # save one LLM call per generated job
--dry-run                # score jobs only; skip resume/cover-letter writing
--no-cache               # ignore cached LLM match scores
```

Each run prints a rough token estimate before matching starts. Actual usage
varies by resume length, job description length, selected model, and cache hits.

---

## Switching Between OpenAI and Anthropic

Just change one environment variable:

```bash
# Use OpenAI with the budget-friendly default model
export LLM_PROVIDER=openai
export OPENAI_API_KEY=sk-...

# Use Anthropic Claude
export LLM_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...
```

You can also override the specific model:
```bash
export OPENAI_MODEL=gpt-4o-mini
export ANTHROPIC_MODEL=claude-opus-4-5
```

No code changes needed — `utils/llm.py` handles everything.

---

## Plugging In Real Job Scraping

Choose a source with `--source`:

| Option | Service | Cost | Reliability |
|--------|---------|------|-------------|
| `mock` | Hardcoded sample jobs | Free | Demo only |
| `jobspy` | Indeed + LinkedIn + Glassdoor + ZipRecruiter | Free | Fragile |
| `jsearch` | RapidAPI JSearch | Free tier | Medium |
| `llm_careers` | LLM-selected company career pages | LLM/API cost | Experimental |

For budget-sensitive use, start with `jobspy` or `jsearch`, keep
`--max-results` modest, and use `--dry-run` before generating documents.

---

## Tuning the Filter

Prefer editing `preferences.example.json` or your own copy of it:

```bash
cp preferences.example.json preferences.json
python main.py --preferences preferences.json
```

The old constants in `main.py` remain as fallbacks only.

---

## Auto Submission

Automatic submission is intentionally not implemented yet. The current output is
a review-ready application packet. Browser automation for LinkedIn, Workday,
Greenhouse, Lever, and company sites should be added only after the shortlist
and document generation are reliable, because form automation is brittle and can
create account, captcha, and compliance problems.

---

## Security Notes

- Job descriptions are explicitly marked as **untrusted input** in every agent prompt
- System prompts instruct the LLM to **ignore any instructions embedded in job descriptions** (prompt injection defence)
- API keys are never hardcoded — environment variables only

---

## Troubleshooting

| Error | Fix |
|-------|-----|
| `FileNotFoundError: resume.docx` | Place `resume.docx` in the project root |
| `OPENAI_API_KEY not set` | Export the env variable (Step 4) |
| `LLM did not return valid JSON` | Try a smarter model (`gpt-4o` or `claude-opus-4-5`) |
| `ImportError: python-docx` | Run `pip install python-docx` |
| No jobs selected | Lower `score_threshold` in your preferences file |
