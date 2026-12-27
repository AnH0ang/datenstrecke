/** The ports of every transform type. The engine holds the same table in `datenstrecke/engine/transforms`. */
import { codeRead } from "./python";

export type Kind = "table" | "model" | "evaluation";
/** What an input takes. A kind of null takes what the code asks for. */
export type Port = { kind: Kind | null; required: boolean };
export type Signature = {
  inputs: Record<string, Port>;
  /** Null means that only the code knows. */
  outputs: Record<string, Kind> | null;
  /** What an input with another name must be. Null means that no other input may be named. */
  more: Port | null;
};
/** A Python function of the project: what its arguments take and what its results are. */
export type FunctionPorts = { inputs: Record<string, string>; ports: Record<string, string> };
export type Functions = Record<string, FunctionPorts>;

/** The port of the main table, on both sides. */
export const DATA = "data";

const table: Port = { kind: "table", required: true };
const model: Port = { kind: "model", required: true };
const rows = { [DATA]: "table" } as const;
const training: Signature = {
  inputs: { [DATA]: table, validation: { kind: "table", required: false } },
  outputs: { model: "model" },
  more: null,
};

const SIGNATURES: Record<string, Signature> = {
  query: { inputs: { [DATA]: table }, outputs: rows, more: { kind: "table", required: false } },
  sql: { inputs: {}, outputs: rows, more: { kind: "table", required: false } },
  split: { inputs: { [DATA]: table }, outputs: null, more: null },
  train: training,
  train_auto: training,
  train_python: training,
  predict: { inputs: { model, [DATA]: table }, outputs: rows, more: null },
  evaluate: { inputs: { model, [DATA]: table }, outputs: { evaluation: "evaluation" }, more: null },
  sync: { inputs: { [DATA]: table }, outputs: rows, more: null },
};
const UNKNOWN: Signature = { inputs: {}, outputs: null, more: { kind: null, required: false } };

const kindOf = (text: string): Kind => (text === "model" ? "model" : text === "evaluation" ? "evaluation" : "table");

/** The ports of one transform. A split has one output per part, a python transform what its function says. */
export function signatureOf(type: string, value: Record<string, unknown>, functions: Functions = {}): Signature {
  if (type === "split") {
    const into = typeof value.into === "object" && value.into !== null ? Object.keys(value.into) : [];
    return { ...(SIGNATURES.split as Signature), outputs: Object.fromEntries(into.map((part) => [part, "table"])) };
  }
  if (type === "python") {
    const own = typeof value.code === "string";
    const found = own ? codeRead(value.code as string) : functions[String(value.function)];
    if (!found) return UNKNOWN;
    return {
      inputs: Object.fromEntries(
        Object.entries(found.inputs).map(([name, takes]) => [name, takes === "model" ? model : table]),
      ),
      outputs: Object.fromEntries(Object.entries(found.ports).map(([port, kind]) => [port, kindOf(kind)])),
      // A new input of code is a new argument, which the edit writes along. Another function is not touched.
      more: own ? { kind: null, required: false } : null,
    };
  }
  return SIGNATURES[type] ?? UNKNOWN;
}
