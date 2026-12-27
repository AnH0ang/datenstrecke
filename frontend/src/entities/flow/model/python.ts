/** The code of a python transform: which ports its function has, and small edits of its signature. */
import type { FunctionPorts, Kind } from "./ports";

type Argument = { name: string; hint: string; start: number; end: number };
type Signature = FunctionPorts & {
  /** What `params` of the transform can set: the arguments after the `*`. */
  params: string[];
  /** Where the arguments start, and the ones that are given by position. */
  open: number;
  positional: Argument[];
};

const HINTS: Record<string, string> = { LazyFrame: "lazy", DataFrame: "eager", Model: "model" };
/** `lazy` for `pl.LazyFrame`, as the engine reads it in `steps/function.py`. */
const hintOf = (text: string) =>
  HINTS[
    text
      .trim()
      .replaceAll(/^['"]|['"]$/g, "")
      .split(".")
      .at(-1) ?? ""
  ];

const TEXTS = /("""|''')[\s\S]*?(?:\1|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|#[^\n]*/g;
const spaces = (text: string) => text.replaceAll(/[^\n]/g, " ");

/** Start and end of every part between commas, up to the bracket that closes. Null without one. */
function partsOf(code: string, open: number): { parts: [number, number][]; close: number } | null {
  const parts: [number, number][] = [];
  let [depth, start] = [0, open + 1];
  for (let at = open; at < code.length; at += 1) {
    const sign = code[at] ?? "";
    if ("([{".includes(sign)) depth += 1;
    if (")]}".includes(sign)) depth -= 1;
    if (depth === 0 || (depth === 1 && sign === ",")) {
      parts.push([start, at]);
      start = at + 1;
    }
    if (depth === 0) return { parts, close: at };
  }
  return null;
}

/** The frames and models that the fields of a TypedDict hold. */
function fieldsOf(code: string, name: string): Record<string, string> {
  const head = new RegExp(
    `^class\\s+${name}\\s*\\([^)]*TypedDict\\s*\\)\\s*:[^\\n]*\\n((?:[ \\t]+[^\\n]*\\n?|\\n)*)`,
    "m",
  );
  const fields = (head.exec(code)?.[1] ?? "").matchAll(/^[ \t]+([A-Za-z_]\w*)[ \t]*:[ \t]*([^=\n]+)/gm);
  return hinted([...fields].map(([, field = "", hint = ""]) => [field, hint]));
}

const hinted = (pairs: [string, string][]): Record<string, string> =>
  Object.fromEntries(pairs.flatMap(([name, text]) => (hintOf(text) ? [[name, hintOf(text) as string]] : [])));

/**
 * The function that a python transform runs: the last one whose result is a frame, a model or a TypedDict of them.
 * The engine has the last word. This one answers while the code is typed.
 */
export function codeRead(code: string): Signature | null {
  // Of the same length as the code, so that every place counts in both. Texts could hold brackets and commas.
  const uncommented = code.replaceAll(TEXTS, (text) => (text.startsWith("#") ? spaces(text) : text));
  const bare = code.replaceAll(TEXTS, spaces);
  let found: Signature | null = null;
  for (const head of bare.matchAll(/^def\s+[A-Za-z_]\w*\s*\(/gm)) {
    const open = head.index + head[0].length - 1;
    const inner = partsOf(bare, open);
    const arrow = inner && /^\s*->([^:]*):/.exec(bare.slice(inner.close + 1));
    if (!inner || !arrow) continue;
    const from = inner.close + 1 + arrow[0].indexOf("->") + 2;
    const result = uncommented.slice(from, from + (arrow[1]?.length ?? 0)).trim();
    const single = hintOf(result);
    const outputs = single ? { [single === "model" ? "model" : "data"]: single } : fieldsOf(uncommented, result);
    if (!Object.keys(outputs).length) continue;
    const all = inner.parts.flatMap(([start, end]) => {
      const text = uncommented.slice(start, end);
      const [, name, hint = ""] = /^\s*(\*{0,2}\w*|\/)\s*(?::([^=]*))?/.exec(text) ?? [];
      const lead = text.length - text.trimStart().length;
      return name ? [{ name, hint, start: start + lead, end: start + text.trimEnd().length }] : [];
    });
    const star = all.findIndex((item) => item.name.startsWith("*"));
    const positional = (star < 0 ? all : all.slice(0, star)).filter((item) => item.name !== "/");
    found = {
      inputs: hinted(positional.map((item) => [item.name, item.hint])),
      ports: Object.fromEntries(
        Object.entries(outputs).map(([port, hint]) => [port, hint === "model" ? "model" : "table"]),
      ),
      params: star < 0 ? [] : all.slice(star + 1).flatMap((item) => (item.name.startsWith("*") ? [] : [item.name])),
      open,
      positional,
    };
  }
  return found;
}

const MODEL = "from datenstrecke import Model";
const imported = (code: string, line: string) => (code.includes(line) ? code : `${line}\n${code}`);

/** Gives the function one more argument, for a dataset that was wired to the transform. */
export function argumentAdd(code: string, name: string, kind: Kind): string {
  const read = codeRead(code);
  if (!read || name in read.inputs) return code;
  // A function that works on tables in memory gets one more of them.
  const eager = Object.values(read.inputs).includes("eager");
  const added = `${name}: ${kind === "model" ? "Model" : eager ? "pl.DataFrame" : "pl.LazyFrame"}`;
  const last = read.positional.at(-1);
  const at = last?.end ?? read.open + 1;
  const wrapped = last && /\n([ \t]*)$/.exec(code.slice(0, last.start));
  const before = last ? (wrapped ? `,\n${wrapped[1]}` : ", ") : "";
  const after = last || /^\s*\)/.test(code.slice(at)) ? "" : ", ";
  const text = code.slice(0, at) + before + added + after + code.slice(at);
  return kind === "model" ? imported(text, MODEL) : text;
}

/** The code that a new python transform starts with: a function that gives back what it reads. */
export function codeTemplate(name: string, inputs: { port: string; kind: Kind }[]): string {
  const model = inputs.find((item) => item.kind === "model");
  const tables = inputs.filter((item) => item.kind !== "model").map((item) => item.port);
  const first = tables[0] ?? "data";
  const type = model ? "pl.DataFrame" : "pl.LazyFrame";
  const argumentsOf = [
    ...(model ? [`${model.port}: Model`] : []),
    ...[first, ...tables.slice(1)].map((port) => `${port}: ${type}`),
  ];
  return [
    "import polars as pl",
    ...(model ? [MODEL] : []),
    "",
    "",
    `def ${name}(${argumentsOf.join(", ")}) -> ${type}:`,
    `    return ${model ? `${model.port}.predict(${first})` : first}`,
    "",
  ].join("\n");
}
