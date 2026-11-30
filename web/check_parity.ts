// Checks that web/scoring.ts gives exactly the same results as the Python engine.
// Run: node --experimental-strip-types web/check_parity.ts
import { readFileSync } from "node:fs";
import { compileSkills, ruleBasedTips, scoreResume } from "./scoring.ts";

const here = new URL(".", import.meta.url);
const skills = compileSkills(JSON.parse(readFileSync(new URL("skills.json", here), "utf8")));
const cases = JSON.parse(readFileSync(new URL("parity_cases.json", here), "utf8"));

let failed = 0;
for (const c of cases) {
  const result = scoreResume(c.resume, c.jd, skills);
  const same = JSON.stringify(result) === JSON.stringify(c.expected)
    && JSON.stringify(ruleBasedTips(result)) === JSON.stringify(c.expected_tips);
  if (!same) {
    failed++;
    console.log(`MISMATCH: ${c.name}\n  python: ${JSON.stringify(c.expected)}\n  ts:     ${JSON.stringify(result)}`);
  }
}
console.log(`${cases.length - failed}/${cases.length} parity cases match.`);
process.exit(failed ? 1 : 0);
