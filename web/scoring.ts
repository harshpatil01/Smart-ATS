// Browser port of ats/engine.py. Keep the two in step: run
// `node --experimental-strip-types web/check_parity.ts` after any change.
// Skills come from skills.json in the repo, so both use the same list.

export type Importance = "required" | "preferred";

export interface SkillDef { id: string; label: string; category: string; aliases: string[] }
export interface SkillsFile { version: number; categories: Record<string, string>; skills: SkillDef[] }

export interface SkillResult {
  id: string; label: string; category: string; importance: Importance;
  in_resume: boolean; jd_phrase: string; resume_phrase: string | null;
}
export interface MatchResult {
  score: number | null;
  required_total: number; required_matched: number;
  preferred_total: number; preferred_matched: number;
  skills: SkillResult[];
}

const WORD = "A-Za-z0-9+#";
const REQUIRED_WEIGHT = 2;
const PREFERRED_WEIGHT = 1;
const PREFERRED_CUES = ["nice to have", "nice-to-have", "preferred", "is a plus", "bonus",
  "desirable", "advantageous", "an advantage", "ideally", "good to have"];
const REQUIRED_CUES = ["requirements", "required", "must have", "must-have", "what you bring",
  "your profile", "qualifications", "you have", "what you'll do", "what you will do",
  "responsibilities", "your tasks", "about the role", "the role"];
const HEADING_MAX_CHARS = 60;
// A bullet line is never a section heading, even when it is short.
const BULLET = /^[-*\u2022\u00b7\u2013]|^\d+[.)]\s/;

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function aliasPattern(alias: string): string {
  const tokens = alias.toLowerCase().match(new RegExp(`[${WORD}]+`, "g"));
  if (!tokens) throw new Error(`alias has no letters or digits: ${alias}`);
  const body = tokens.map(escapeRe).join(`[^${WORD}]+`);
  return `(?<![${WORD}])${body}(?:s|es)?(?![${WORD}])`;
}

export interface CompiledSkill extends SkillDef { pattern: RegExp }

export function compileSkills(file: SkillsFile): CompiledSkill[] {
  return file.skills.map((s) => {
    const aliases = [...s.aliases].sort((a, b) => b.length - a.length);
    return { ...s, pattern: new RegExp(aliases.map(aliasPattern).join("|"), "i") };
  });
}

const hasCue = (line: string, cues: string[]) => {
  const low = line.toLowerCase();
  return cues.some((c) => low.includes(c));
};

// Python's str.strip() and splitlines() for the characters that matter here.
const LINE_BREAKS = new RegExp("\\r\\n|[\\n\\r\\v\\f\\x1c\\x1d\\x1e\\x85\\u2028\\u2029]");
const splitLines = (text: string) => text.split(LINE_BREAKS);

export function jdSkills(jd: string, skills: CompiledSkill[]): Map<string, [Importance, string]> {
  const found = new Map<string, [Importance, string]>();
  let section: Importance = "required";
  for (const line of splitLines(jd)) {
    const stripped = line.trim();
    if (!stripped) continue;
    const isHeading = stripped.length <= HEADING_MAX_CHARS && !BULLET.test(stripped);
    if (isHeading && hasCue(stripped, PREFERRED_CUES)) section = "preferred";
    else if (isHeading && hasCue(stripped, REQUIRED_CUES)) section = "required";
    const importance: Importance = hasCue(stripped, PREFERRED_CUES) ? "preferred" : section;
    for (const skill of skills) {
      const m = stripped.match(skill.pattern);
      if (!m) continue;
      const prev = found.get(skill.id);
      if (!prev || (prev[0] === "preferred" && importance === "required")) found.set(skill.id, [importance, m[0]]);
    }
  }
  return found;
}

export function scoreResume(resume: string, jd: string, skills: CompiledSkill[]): MatchResult {
  const wanted = jdSkills(jd, skills);
  const results: SkillResult[] = [];
  for (const skill of skills) {
    const w = wanted.get(skill.id);
    if (!w) continue;
    const m = resume.match(skill.pattern);
    results.push({ id: skill.id, label: skill.label, category: skill.category, importance: w[0],
      in_resume: m !== null, jd_phrase: w[1], resume_phrase: m ? m[0] : null });
  }
  const req = results.filter((r) => r.importance === "required");
  const pref = results.filter((r) => r.importance === "preferred");
  const total = REQUIRED_WEIGHT * req.length + PREFERRED_WEIGHT * pref.length;
  const got = REQUIRED_WEIGHT * req.filter((r) => r.in_resume).length
    + PREFERRED_WEIGHT * pref.filter((r) => r.in_resume).length;
  return {
    score: total ? Math.floor((100 * got) / total + 0.5) : null,
    required_total: req.length, required_matched: req.filter((r) => r.in_resume).length,
    preferred_total: pref.length, preferred_matched: pref.filter((r) => r.in_resume).length,
    skills: results,
  };
}

const TIP_BY_CATEGORY: Record<string, string> = {
  adops: "{label}: if you have done this, name it in the bullet for that role and say what you did.",
  data: "{label}: if you have used it, add it to your skills line and to one bullet that shows a result.",
  automation: "{label}: if you have built with it, describe one workflow you automated and what it replaced.",
  ai: "{label}: if you have applied it, link a project that shows it and say how you checked the results.",
  supply: "{label}: if it came up in your studies or work, mention the project or course where you used it.",
  tools: "{label}: if you use it, list it in your tools line.",
  ways: "{label}: show it through an example in a bullet rather than listing it as a trait.",
};

export function ruleBasedTips(result: MatchResult, limit = 5): string[] {
  const missing = result.skills.filter((s) => !s.in_resume);
  // Stable sort: required first, otherwise keep skills.json order (same as Python's sorted()).
  const ordered = [...missing].sort((a, b) => Number(a.importance !== "required") - Number(b.importance !== "required"));
  const tips = ordered.slice(0, limit).map((r) => TIP_BY_CATEGORY[r.category].replace("{label}", r.label));
  if (!tips.length && result.score !== null) {
    tips.push("Every skill the job ad names is already in your resume. Check that the strongest ones appear in your most recent role.");
  }
  return tips;
}

/** Every place a matched skill appears in the resume, for highlighting. */
export function resumeHighlights(resume: string, result: MatchResult, skills: CompiledSkill[]) {
  const matched = new Set(result.skills.filter((s) => s.in_resume).map((s) => s.id));
  const spans: { start: number; end: number; skillId: string }[] = [];
  for (const skill of skills) {
    if (!matched.has(skill.id)) continue;
    const re = new RegExp(skill.pattern.source, "gi");
    for (const m of resume.matchAll(re)) spans.push({ start: m.index!, end: m.index! + m[0].length, skillId: skill.id });
  }
  // Drop overlaps, keeping the earliest and then longest span.
  spans.sort((a, b) => a.start - b.start || b.end - a.end);
  const out: typeof spans = [];
  for (const s of spans) if (!out.length || s.start >= out[out.length - 1].end) out.push(s);
  return out;
}
