"""Keyword-coverage scoring for a resume against a job description.

The idea is simple and fully explainable:

1. Find which skills from ``skills.json`` the job description mentions.
2. Decide for each one whether it is *required* or *nice to have*, based on
   the section of the job ad it appears in.
3. Check which of those skills the resume mentions.
4. Score = weighted share of the job's skills that the resume covers
   (required skills count double).

The same input always gives the same score, and every point can be traced
back to a phrase in the job ad and a phrase in the resume. This is keyword
coverage, not a copy of how any real applicant tracking system ranks people.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

SKILLS_PATH = Path(__file__).with_name("skills.json")

REQUIRED_WEIGHT = 2
PREFERRED_WEIGHT = 1

# Characters that count as part of a word. "+" and "#" keep C++ and C# whole.
WORD = "A-Za-z0-9+#"

# Phrases that switch the job ad into a "nice to have" section, or mark one line as optional.
PREFERRED_CUES = (
    "nice to have", "nice-to-have", "preferred", "is a plus", "bonus",
    "desirable", "advantageous", "an advantage", "ideally", "good to have",
)
# Phrases that switch back to a "required" section.
REQUIRED_CUES = (
    "requirements", "required", "must have", "must-have", "what you bring",
    "your profile", "qualifications", "you have", "what you'll do", "what you will do",
    "responsibilities", "your tasks", "about the role", "the role",
)
HEADING_MAX_CHARS = 60
# A bullet line is never a section heading, even when it is short.
BULLET = re.compile(r"^[-*\u2022\u00b7\u2013]|^\d+[.)]\s")


@dataclass
class Skill:
    id: str
    label: str
    category: str
    aliases: list[str]
    pattern: re.Pattern = field(repr=False)


@dataclass
class SkillResult:
    id: str
    label: str
    category: str
    importance: str  # "required" or "preferred"
    in_resume: bool
    jd_phrase: str  # first phrase in the job ad that matched
    resume_phrase: str | None  # first phrase in the resume that matched


@dataclass
class MatchResult:
    score: int | None  # 0-100, or None when the job ad names no known skills
    required_total: int
    required_matched: int
    preferred_total: int
    preferred_matched: int
    skills: list[SkillResult]

    @property
    def matched(self) -> list[SkillResult]:
        return [s for s in self.skills if s.in_resume]

    @property
    def missing(self) -> list[SkillResult]:
        return [s for s in self.skills if not s.in_resume]

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "required_total": self.required_total,
            "required_matched": self.required_matched,
            "preferred_total": self.preferred_total,
            "preferred_matched": self.preferred_matched,
            "skills": [s.__dict__ for s in self.skills],
        }


def alias_pattern(alias: str) -> str:
    """Turn an alias like "Power BI" into a regex that matches it as whole words.

    Any run of spaces or punctuation between the words is allowed, so
    "power bi", "Power-BI" and "power  bi" all match. A trailing "s" or "es"
    is allowed so "dashboard" also finds "dashboards".
    """
    tokens = re.findall(f"[{WORD}]+", alias.lower())
    if not tokens:
        raise ValueError(f"alias has no letters or digits: {alias!r}")
    body = f"[^{WORD}]+".join(re.escape(t) for t in tokens)
    return f"(?<![{WORD}]){body}(?:s|es)?(?![{WORD}])"


@lru_cache(maxsize=1)
def load_skills(path: str = str(SKILLS_PATH)) -> tuple[Skill, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    skills = []
    for raw in data["skills"]:
        # Longest aliases first, so "power automate desktop" wins over "power automate".
        aliases = sorted(raw["aliases"], key=len, reverse=True)
        pattern = re.compile("|".join(alias_pattern(a) for a in aliases), re.IGNORECASE)
        skills.append(Skill(raw["id"], raw["label"], raw["category"], raw["aliases"], pattern))
    return tuple(skills)


def _has_cue(line: str, cues: tuple[str, ...]) -> bool:
    low = line.lower()
    return any(cue in low for cue in cues)


def jd_skills(jd_text: str, skills: tuple[Skill, ...] | None = None) -> dict[str, tuple[str, str]]:
    """Return {skill_id: (importance, matched_phrase)} for skills named in the job ad.

    The ad is read line by line. A short line that is not a bullet counts as a
    heading: a heading with a "nice to have" cue starts an optional section and
    one with a "requirements" cue starts a required section. Any other line that
    contains a "nice to have" cue (for example "- Python is a plus") marks only
    that line as optional.
    A skill that appears as required anywhere counts as required.
    """
    skills = skills or load_skills()
    found: dict[str, tuple[str, str]] = {}
    section = "required"
    for line in jd_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        is_heading = len(stripped) <= HEADING_MAX_CHARS and not BULLET.match(stripped)
        if is_heading and _has_cue(stripped, PREFERRED_CUES):
            section = "preferred"
        elif is_heading and _has_cue(stripped, REQUIRED_CUES):
            section = "required"
        importance = "preferred" if _has_cue(stripped, PREFERRED_CUES) else section
        for skill in skills:
            m = skill.pattern.search(stripped)
            if not m:
                continue
            previous = found.get(skill.id)
            if previous is None or (previous[0] == "preferred" and importance == "required"):
                found[skill.id] = (importance, m.group(0))
    return found


def score_resume(resume_text: str, jd_text: str, skills: tuple[Skill, ...] | None = None) -> MatchResult:
    """Score how well a resume covers the skills a job description asks for."""
    skills = skills or load_skills()
    wanted = jd_skills(jd_text, skills)
    results: list[SkillResult] = []
    for skill in skills:  # keep skills.json order so output is stable
        if skill.id not in wanted:
            continue
        importance, jd_phrase = wanted[skill.id]
        m = skill.pattern.search(resume_text)
        results.append(SkillResult(
            id=skill.id, label=skill.label, category=skill.category, importance=importance,
            in_resume=m is not None, jd_phrase=jd_phrase, resume_phrase=m.group(0) if m else None,
        ))

    req = [r for r in results if r.importance == "required"]
    pref = [r for r in results if r.importance == "preferred"]
    total = REQUIRED_WEIGHT * len(req) + PREFERRED_WEIGHT * len(pref)
    got = (REQUIRED_WEIGHT * sum(r.in_resume for r in req)
           + PREFERRED_WEIGHT * sum(r.in_resume for r in pref))
    # Round half up, the same way the web app's Math.round does.
    score = int(100 * got / total + 0.5) if total else None
    return MatchResult(
        score=score,
        required_total=len(req), required_matched=sum(r.in_resume for r in req),
        preferred_total=len(pref), preferred_matched=sum(r.in_resume for r in pref),
        skills=results,
    )


TIP_BY_CATEGORY = {
    "adops": "{label}: if you have done this, name it in the bullet for that role and say what you did.",
    "data": "{label}: if you have used it, add it to your skills line and to one bullet that shows a result.",
    "automation": "{label}: if you have built with it, describe one workflow you automated and what it replaced.",
    "ai": "{label}: if you have applied it, link a project that shows it and say how you checked the results.",
    "supply": "{label}: if it came up in your studies or work, mention the project or course where you used it.",
    "tools": "{label}: if you use it, list it in your tools line.",
    "ways": "{label}: show it through an example in a bullet rather than listing it as a trait.",
}


def rule_based_tips(result: MatchResult, limit: int = 5) -> list[str]:
    """Plain suggestions for the missing skills, required ones first.

    This is the fallback when no AI is available. It never claims the person has
    a skill; every tip starts with "if you have".
    """
    missing = sorted(result.missing, key=lambda r: r.importance != "required")
    tips = [TIP_BY_CATEGORY[r.category].format(label=r.label) for r in missing[:limit]]
    if not tips and result.score is not None:
        tips.append("Every skill the job ad names is already in your resume. Check that the strongest ones appear in your most recent role.")
    return tips
