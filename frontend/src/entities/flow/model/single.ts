/** A transform that is one op of the query builder, seen as that op and written back from it. */
import { nameFree, nodeSet } from "./edits";
import { type Files, type FlowNode, graphDerive, type Value } from "./graph";
import { DATA, OTHER, SINGLES } from "./ports";

/** What every transform has. Everything else is a setting of the op. */
const COMMON = new Set("type description group inputs outputs rebuild enabled pool timeout retries".split(" "));
/** The ops whose setting is one value. As transforms they have a name for it. */
const ALONE: Record<string, string> = { filter: "where", sort: "order", limit: "rows" };

const plain = (value: unknown): value is Value => typeof value === "object" && value !== null && !Array.isArray(value);
const without = (value: Value, names: Iterable<string>): Value => {
  const gone = new Set(names);
  return Object.fromEntries(Object.entries(value).filter(([name]) => !gone.has(name)));
};

/** The op as it would stand in a query, so that both have one form. */
export function singleOp(node: FlowNode): Value {
  const { type, value } = node;
  const own = without(value, COMMON);
  const wired = Object.entries(SINGLES[type]?.spare ?? {}).filter(([, port]) =>
    node.outputs.some((slot) => slot.port === port && slot.data),
  );
  const spare = Object.fromEntries(wired);
  const alone = ALONE[type];
  if (alone) return { [type]: wired.length ? { [alone]: own[alone] ?? "", ...spare } : (own[alone] ?? "") };
  const others = node.inputs.map((slot) => slot.port).filter((port) => port !== DATA);
  const reads = SINGLES[type]?.ports.more ? { with: others } : others.includes(OTHER) ? { with: OTHER } : {};
  return { [type]: { ...reads, ...own, ...spare } };
}

/** Where an error of the transform is shown in the form of the op. */
export const singleField = (type: string, field: string): string =>
  field === "" || field === ALONE[type] ? type : `${type}.${field}`;

/** Write the settings of the op back. An output that it names gets a dataset, and loses it with the setting. */
export function singleSet(files: Files, transform: string, op: Value): Files {
  const node = graphDerive(files).byName[transform];
  if (!node) return files;
  const value = op[node.type];
  const inner = plain(value) ? value : {};
  const spare = SINGLES[node.type]?.spare ?? {};
  const alone = ALONE[node.type];
  const after = alone
    ? { [alone]: plain(value) ? value[alone] : value }
    : without(inner, ["with", ...Object.keys(spare)]);
  const before = without(node.value, COMMON);
  let result = files;
  for (const name of new Set([...Object.keys(after), ...Object.keys(before)]))
    if (JSON.stringify(before[name]) !== JSON.stringify(after[name]))
      result = nodeSet(result, transform, [name], after[name]);

  const wired = (node.value.outputs ?? {}) as Record<string, string>;
  const outputs = { ...wired };
  const stem = (node.value.inputs as Record<string, string> | undefined)?.[DATA] ?? transform;
  const taken = graphDerive(files).nodes.map((item) => item.name);
  for (const [setting, port] of Object.entries(spare)) {
    if (!inner[setting]) delete outputs[port];
    else outputs[port] ??= nameFree(`${stem}_${port}`, [...taken, ...Object.values(outputs)]);
  }
  return JSON.stringify(outputs) === JSON.stringify(wired) ? result : nodeSet(result, transform, ["outputs"], outputs);
}
