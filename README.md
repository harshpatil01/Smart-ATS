# Smart ATS

**Resume Keyword Matching**

**See how well your resume covers the skills a job ad asks for, and see exactly why.**

[Live app](https://smart-ats-resume-keyword-matcher.lovable.app) · [How scoring works](#how-it-works) · Personal project · MIT

![Smart ATS: the sample resume with matched skills highlighted and missing ones noted in the margin](docs/screenshot.png)

## Why I built it

When you apply for jobs, you're told to "tailor your resume to the job ad" without anyone saying what's missing. The first version of this tool asked a language model for a match percentage, but the number changed every time I ran it and couldn't be explained. This version gives the same answer for the same input, and every point traces back to a phrase in the job ad and a phrase in the resume.

## What it does

- Reads a job ad and finds the skills it names, out of 88 skills with aliases (GAM = Google Ad Manager, S&OP = sales and operations planning, ...).
- Works out which of those skills are **required** and which are **nice to have** from the ad's own sections.
- Checks your resume (PDF, DOCX, TXT or pasted text) for each skill.
- Gives a keyword-coverage score, highlights what it found and lists what's missing.
- Suggests fixes for the gaps. The rule-based tips always work; optional AI tips are capped and never tell you to claim a skill you don't have.

## Two ways to use it

| | Web app (Lovable) | Local app (Streamlit) |
|---|---|---|
| Where | [smart-ats-resume-keyword-matcher.lovable.app](https://smart-ats-resume-keyword-matcher.lovable.app) | `streamlit run application_ats.py` |
| Resume privacy | Scored in your browser; nothing is uploaded unless you ask for AI tips | Runs on your machine |
| AI tips | Lovable AI (Gemini Flash-Lite), 3 requests per visitor per day and 60 per day in total, enforced on the server; falls back to the rule-based tips | Optional, with your own OpenAI key |

## How it works

```mermaid
flowchart LR
    JD[Job ad] --> S1[Find skills<br/>from skills.json]
    S1 --> S2[Required or<br/>nice to have?]
    CV[Resume] --> S3[Which skills does<br/>the resume mention?]
    S2 --> S3
    S3 --> SC[Score = weighted<br/>coverage]
    SC --> T[Tips for the gaps]
```

1. **Find skills.** Every alias in [`ats/skills.json`](ats/skills.json) is matched as whole words, case-insensitive, with any spacing or punctuation between words and simple plurals. "Power-BI dashboards" matches *Power BI* and *Dashboards*; "Sapphire" does not match *SAP*.
2. **Required or nice to have.** The ad is read line by line. A short heading such as "Nice to have" or "Preferred" starts an optional section, and "Requirements" or "Your tasks" starts a required one. A bullet like "Python is a plus" is optional on its own. If a skill appears in both, it counts as required.
3. **Score.** Required skills count 2, nice-to-have skills count 1. Score = points covered ÷ points possible, rounded.
4. **Tips.** Missing required skills come first. Each tip starts with "if you have…".

The web app reads `web/skills.json` and `web/samples.json` from this repo and runs the same logic in TypeScript ([`web/scoring.ts`](web/scoring.ts)). A parity check runs both versions on 13 cases and fails CI if they ever disagree.

## Results on the sample set

The repo includes three synthetic job ads and two fictional resumes ([`samples/`](samples)). These are the scores the engine gives:

| Job ad | Ad ops resume | Supply chain resume |
|---|---:|---:|
| Ad operations specialist | **56%** | 20% |
| Junior supply chain analyst | 45% | **65%** |
| Marketing data analyst | **52%** | 18% |

The test suite checks that the resume written for each track ranks first for its own job. That's a sanity check, not an accuracy figure. Five samples can't show how well this works on real resumes.

## Limitations

- **This is keyword coverage, not a real ATS.** Real applicant tracking systems differ from vendor to vendor, and many don't score candidates at all. Don't treat the percentage as a pass mark.
- If you describe a skill in your own words ("set up display and print campaigns") rather than with a listed alias ("campaign setup"), it shows as missing. That's on purpose, because it shows the wording a recruiter scanning for keywords would miss, but it does mean the tool can't recognise synonyms it doesn't know.
- The skills list is weighted towards the roles I apply for (ad ops, data, automation, supply chain). A software engineering job ad will score poorly because those skills aren't in the list.
- Section detection relies on common English headings. An unusual layout can push nice-to-have skills into the required group.

## Run it locally

```sh
git clone https://github.com/harshpatil01/Smart-ATS.git
cd Smart-ATS
pip install -r requirements.txt
streamlit run application_ats.py
```

For the optional OpenAI tips, copy `.env.example` to `.env` and add your key. Everything else works without one.

Tests:

```sh
pytest -q                                            # 21 tests
node --experimental-strip-types web/check_parity.ts  # web scoring matches Python
```

After changing `ats/skills.json` or the samples, run `python scripts/export_web.py` to refresh the files the web app reads.

## Project structure

```
ats/
  engine.py         scoring logic and rule-based tips
  skills.json       88 skills and their aliases (edit this to add skills)
  extract.py        text from PDF / DOCX / TXT
application_ats.py  Streamlit app
samples/            synthetic job ads and fictional resumes
scripts/export_web.py  exports skills, samples and parity cases to web/
web/                files the Lovable app reads, plus the TypeScript port
tests/              pytest tests and fixtures
```

## AI tips: what keeps them honest

- They only run when you click, after a note that says what gets sent.
- The prompt says never to invent experience, and every tip for a missing skill starts with "If you have…".
- A server-side check removes any "rewrite" example line that mentions a skill your resume doesn't show. Lines for missing skills are labelled "Template — use only if true".
- No resume text, job ad or IP address is stored. The only thing kept is a salted hash per visitor for the daily limit, and those rows are deleted after 7 days.

## Tech stack

Python, pytest, Streamlit, PyPDF2, python-docx · TypeScript, React (Lovable), pdf.js, mammoth · GitHub Actions

## Authorship

Personal project. I built the original Streamlit version myself. The 2026 rebuild (scoring engine, tests, TypeScript port) was written with Claude (AI), and the web UI was generated with Lovable from a written brief.

## What I learned

- **A score you can't explain isn't worth much.** My first version asked an AI model for a match percentage. The same resume got a different number on every run, and I couldn't say why. Counting which of the job ad's skills a resume actually shows is less clever, but anyone can check it.
- **Required and nice-to-have skills aren't equal.** Job ads usually split them into sections, so reading those sections and weighting required skills double made the score much closer to how I read an ad myself.
- **Two versions of the same logic need a referee.** The scoring runs in Python and, for the web app, in TypeScript. A shared set of test cases that both must pass caught small differences, such as how a line counts as a heading.
- **AI features need guardrails, not just prompts.** In testing, the AI tips once suggested a skill the resume didn't have. Telling the model "don't invent things" wasn't enough. I added a server-side check that removes those lines, plus usage limits and a fallback that works without AI.
- **Working with AI tools.** I built the original app on my own. For this rebuild I used Claude to write most of the code and Lovable to generate the UI. My part was deciding what the tool should measure, what counts as honest output, and checking that the results made sense.

## License

MIT
