/** Regular expressions from examples: somebody marks a part of a text, and this finds what the parts have in common. */

export type Example = { text: string; start: number; end: number };
export type Suggestion = { pattern: string; hits: number };

/** Rust, which runs the pattern, and JavaScript agree on these escapes. */
const escaped = (text: string) => text.replaceAll(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The pattern as JavaScript, to show what it finds. Null when it is not a pattern, or one that only Rust knows. */
export function patternTry(pattern: string): RegExp | null {
  const insensitive = pattern.startsWith("(?i)");
  try {
    return new RegExp(insensitive ? pattern.slice(4) : pattern, insensitive ? "iu" : "u");
  } catch {
    return null;
  }
}

/** What each pair of brackets finds in a text. */
export const found = (pattern: string, text: string): (string | null)[] =>
  patternTry(pattern)
    ?.exec(text)
    ?.slice(1)
    .map((part) => part ?? null) ?? [];

export const groups = (pattern: string): number => (patternTry(`${pattern}|`)?.exec("")?.length ?? 1) - 1;

/** What can stand for the marked text, with how wide it is, from narrow to wide. */
function bodies(marked: string[], next: string | undefined): [string, number][] {
  const all = (pattern: string) => marked.every((text) => new RegExp(`^(?:${pattern})$`, "u").test(text));
  const [length] = new Set(marked.map((text) => text.length));
  const same = length !== undefined && marked.every((text) => text.length === length);
  const known = [
    ...(same && marked.length > 1 ? [`\\d{${length}}`, `[A-Z]{${length}}`] : ["", ""]),
    "\\d+",
    "\\d+[.,]\\d+",
    "[A-Z]+",
    "[a-z]+",
    "\\p{L}+",
    "\\w+",
    ...(next ? [`[^${/[\]\\^-]/.test(next) ? `\\${next}` : next}]+`] : []),
    "\\S+",
    ".+",
  ];
  return known.map((body, width): [string, number] => [body, width]).filter(([body]) => body !== "" && all(body));
}

/** What can stand in front of the marked text: nothing, the start, or the words that all examples share there. */
function befores(examples: Example[]): string[] {
  const lefts = examples.map((item) => item.text.slice(0, item.start));
  const [first = ""] = lefts;
  const shared = [...first.matchAll(/(?=(\S*\s*)$)/g)].map((match) => match[1] ?? "");
  const words = [/\S+\s*$/, /[^\p{L}\p{N}\s]+\s*$/u, /\S$/].flatMap((end) => end.exec(first)?.[0] ?? []);
  const endings = [...new Set([...words, ...shared])].filter(
    (text) => text !== "" && !/\d/.test(text) && lefts.every((left) => left.endsWith(text)),
  );
  return ["", ...(lefts.every((left) => left === "") ? ["^"] : []), ...endings.map(escaped)];
}

function afters(examples: Example[]): string[] {
  const rights = examples.map((item) => item.text.slice(item.end));
  const [first = ""] = rights;
  const next = first.charAt(0);
  return [
    "",
    ...(rights.every((right) => right === "") ? ["$"] : []),
    ...(next && !/[\p{L}\p{N}]/u.test(next) && rights.every((right) => right.startsWith(next)) ? [escaped(next)] : []),
  ];
}

/**
 * Patterns that find exactly the marked part in every example. Narrow ones that fit many other values come first.
 * `texts` are values of the column, to count in.
 */
export function patternsSuggest(examples: Example[], texts: string[], most = 4): Suggestion[] {
  const marked = examples.map((item) => item.text.slice(item.start, item.end));
  if (!examples.length || marked.some((text) => text === "")) return [];
  const right = examples[0]?.text.charAt(examples[0].end);
  const suggestions: (Suggestion & { answers: string; score: number })[] = [];
  for (const [body, width] of bodies(marked, right)) {
    for (const before of befores(examples)) {
      for (const after of afters(examples)) {
        const pattern = `${before}(${body})${after}`;
        const fits = examples.every(({ text, start }, index) => {
          const match = patternTry(pattern)?.exec(text);
          const [whole = "", part = ""] = match ?? [];
          return (
            match !== null &&
            match !== undefined &&
            part === marked[index] &&
            match.index + whole.indexOf(part) === start
          );
        });
        if (!fits) continue;
        const answers = texts.map((text) => found(pattern, text)[0] ?? null);
        const same = JSON.stringify(answers);
        // Two patterns that find the same are one choice, and the shorter one is easier to read.
        const twin = suggestions.find((item) => item.answers === same);
        if (twin) {
          if (pattern.length < twin.pattern.length) twin.pattern = pattern;
          continue;
        }
        const hits = answers.filter((answer) => answer !== null).length;
        // A wide pattern finds something nearly everywhere, and often the wrong thing.
        suggestions.push({ pattern, hits, answers: same, score: hits / Math.max(texts.length, 1) - width / 10 });
      }
    }
  }
  return suggestions
    .toSorted((a, b) => b.score - a.score)
    .slice(0, most)
    .map(({ pattern, hits }) => ({ pattern, hits }));
}
