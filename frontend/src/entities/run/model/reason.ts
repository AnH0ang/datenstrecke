import { plural, t } from "@lingui/core/macro";

/** What `datenstrecke/runs/plan.py` says about a step. Several reasons stand behind each other, with a semicolon between them. */
const REASONS: Record<string, string> = {
  disabled: t`disabled`,
  forced: t`forced`,
  current: t`current`,
  "never built": t`never built`,
  "snapshot missing": t`snapshot missing`,
  "definition changed": t`definition changed`,
  "source changed": t`source changed`,
  "code changed": t`code changed`,
  "dependencies changed": t`dependencies changed`,
  "keeps no snapshot": t`keeps no snapshot`,
  "read in place": t`read in place`,
  "rebuilt only on request": t`rebuilt only on request`,
  "waits for an approval": t`waits for an approval`,
  "already built with this definition": t`already built with this definition`,
};
const PATTERNS: [RegExp, (...found: string[]) => string][] = [
  [/^upstream rebuilt: (.+)$/, (names = "") => t`upstream rebuilt: ${names}`],
  [/^upstream changed: (.+)$/, (names = "") => t`upstream changed: ${names}`],
  [/^(\d+) checks? to run$/, (count) => plural(Number(count), { one: "# check to run", other: "# checks to run" })],
  [
    /^needs (.+), which is disabled and was never built$/,
    (name = "") => t`needs ${name}, which is disabled and was never built`,
  ],
  [/^(\S+) changed to (.*)$/, (name = "", value = "") => t`${name} changed to ${value}`],
];

function translated(reason: string): string {
  const known = REASONS[reason];
  if (known) return known;
  for (const [pattern, say] of PATTERNS) {
    const found = pattern.exec(reason);
    if (found) return say(...found.slice(1));
  }
  return reason;
}

/** Why a step runs or does not, in the language of the page. */
export const reasonText = (reason: string): string => reason.split("; ").map(translated).join("; ");
