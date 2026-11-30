"""Export the skills list, sample texts and parity cases for the web app.

The Lovable app reads these files from GitHub, so the Python engine and the web
app always use the same skills list. Run after changing skills.json or samples:

    python scripts/export_web.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ats.engine import SKILLS_PATH, rule_based_tips, score_resume  # noqa: E402

WEB = ROOT / "web"
JOBS = ROOT / "samples" / "jobs"
RESUMES = ROOT / "samples" / "resumes"
CASES = ROOT / "tests" / "fixtures" / "parity_cases.json"


def title_of(path: Path) -> str:
    return path.read_text(encoding="utf-8").splitlines()[0].strip()


def main() -> None:
    WEB.mkdir(exist_ok=True)
    (WEB / "skills.json").write_text(SKILLS_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    samples = {
        "jobs": [{"id": p.stem, "title": title_of(p), "text": p.read_text(encoding="utf-8")}
                 for p in sorted(JOBS.glob("*.txt"))],
        "resumes": [{"id": p.stem, "title": title_of(p), "text": p.read_text(encoding="utf-8")}
                    for p in sorted(RESUMES.glob("*.txt"))],
    }
    (WEB / "samples.json").write_text(json.dumps(samples, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Expected results for every sample pair plus the hand-written edge cases.
    # The TypeScript port is checked against these so both give identical scores.
    pairs = [(r["text"], j["text"], f"{r['id']} vs {j['id']}") for j in samples["jobs"] for r in samples["resumes"]]
    edge = json.loads((ROOT / "tests" / "fixtures" / "edge_cases.json").read_text(encoding="utf-8"))
    pairs += [(c["resume"], c["jd"], c["name"]) for c in edge]
    cases = []
    for resume, jd, name in pairs:
        result = score_resume(resume, jd)
        cases.append({"name": name, "resume": resume, "jd": jd,
                      "expected": result.to_dict(), "expected_tips": rule_based_tips(result)})
    CASES.write_text(json.dumps(cases, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (WEB / "parity_cases.json").write_text(CASES.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Wrote web/skills.json, web/samples.json and {len(cases)} parity cases.")


if __name__ == "__main__":
    main()
