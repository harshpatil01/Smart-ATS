import json
from pathlib import Path

import pytest

from ats.engine import alias_pattern, jd_skills, load_skills, rule_based_tips, score_resume

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "samples" / "jobs"
RESUMES = ROOT / "samples" / "resumes"


def ids(result, in_resume=None):
    return {s.id for s in result.skills if in_resume is None or s.in_resume == in_resume}


# --- skills list -------------------------------------------------------------

def test_skill_ids_are_unique_and_categories_known():
    data = json.loads((ROOT / "ats" / "skills.json").read_text())
    skill_ids = [s["id"] for s in data["skills"]]
    assert len(skill_ids) == len(set(skill_ids))
    assert {s["category"] for s in data["skills"]} <= set(data["categories"])


def test_every_alias_compiles():
    for skill in load_skills():
        for alias in skill.aliases:
            alias_pattern(alias)


# --- matching ----------------------------------------------------------------

@pytest.mark.parametrize("text", ["Power BI", "power-bi", "POWER  BI", "Power BI dashboards"])
def test_alias_matches_spacing_and_case_variants(text):
    result = score_resume(text, "Requirements\n- Power BI")
    assert result.required_matched == 1


def test_no_partial_word_matches():
    result = score_resume("Sapphire project, clean data", "Requirements\n- SAP\n- Lean")
    assert ids(result, in_resume=True) == set()


def test_plural_matches():
    result = score_resume("Built three dashboards", "Requirements\n- Dashboard design")
    assert "dashboards" in ids(result, in_resume=True)


def test_symbols_inside_skill_names():
    result = score_resume("Prepared S&OP decks, trafficked in GAM", "Must have\n- S&OP\n- Google Ad Manager")
    assert {"sop", "gam", "ad-trafficking"} >= ids(result, in_resume=True) >= {"sop", "gam"}


# --- required vs nice to have -------------------------------------------------

def test_nice_to_have_section():
    found = jd_skills("Requirements\n- Excel\n\nNice to have\n- Python\n- SQL")
    assert found["excel"][0] == "required"
    assert found["python"][0] == "preferred"
    assert found["sql"][0] == "preferred"


def test_inline_plus_marks_only_that_line():
    found = jd_skills("Requirements\n- Python is a plus\n- Excel")
    assert found["python"][0] == "preferred"
    assert found["excel"][0] == "required"


def test_required_wins_when_skill_appears_twice():
    found = jd_skills("Nice to have\n- SQL\nRequirements\n- SQL and Excel")
    assert found["sql"][0] == "required"


# --- scoring ------------------------------------------------------------------

def test_score_weights_required_double():
    # 1 required (Excel) matched, 1 preferred (Python) missing: 2 / (2 + 1) = 67
    result = score_resume("Excel", "Requirements\n- Excel\nNice to have\n- Python")
    assert result.score == 67


def test_full_and_zero_coverage():
    jd = "Requirements\n- SQL\n- Power BI"
    assert score_resume("SQL and Power BI", jd).score == 100
    assert score_resume("", jd).score == 0


def test_no_known_skills_gives_no_score():
    result = score_resume("Python", "We are looking for a friendly person.")
    assert result.score is None
    assert rule_based_tips(result) == []


def test_same_input_same_score():
    jd = (JOBS / "ad-operations-specialist.txt").read_text()
    cv = (RESUMES / "sample-resume-ad-ops.txt").read_text()
    assert score_resume(cv, jd).to_dict() == score_resume(cv, jd).to_dict()


# --- tips ---------------------------------------------------------------------

def test_tips_list_required_gaps_first_and_never_claim_skills():
    result = score_resume("Excel", "Requirements\n- Excel\n- SQL\nNice to have\n- Python")
    tips = rule_based_tips(result)
    assert tips[0].startswith("SQL:")
    assert all("if you" in t or "show it" in t for t in tips)


# --- evaluation on the sample set ---------------------------------------------

@pytest.mark.parametrize("job, best_resume", [
    ("ad-operations-specialist", "sample-resume-ad-ops"),
    ("junior-supply-chain-analyst", "sample-resume-supply-chain"),
    ("marketing-data-analyst", "sample-resume-ad-ops"),
])
def test_on_track_resume_scores_higher(job, best_resume):
    jd = (JOBS / f"{job}.txt").read_text()
    scores = {p.stem: score_resume(p.read_text(), jd).score for p in RESUMES.glob("*.txt")}
    assert max(scores, key=scores.get) == best_resume


def test_parity_cases_are_up_to_date():
    """web/parity_cases.json must match the current engine (run scripts/export_web.py)."""
    cases = json.loads((ROOT / "tests" / "fixtures" / "parity_cases.json").read_text())
    for case in cases:
        result = score_resume(case["resume"], case["jd"])
        assert result.to_dict() == case["expected"], case["name"]
        assert rule_based_tips(result) == case["expected_tips"], case["name"]
