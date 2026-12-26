import type { ELK as Elk } from "elkjs/lib/elk-api";

import { layout, type LayoutGraph, type Positions } from "./layout";

export { frameAround, GRID, outputShare } from "./layout";
export type { Direction, Frame, LayoutGraph, Positions, Size } from "./layout";

let engine: Promise<Elk> | null = null;
const known = new Map<string, Positions>();

/** ELK in a web worker, loaded with the first graph. */
async function engineLoad(): Promise<Elk> {
  const [{ default: ELK }, { default: Worker }] = await Promise.all([
    import("elkjs/lib/elk-api"),
    import("elkjs/lib/elk-worker.min.js?worker"),
  ]);
  return new ELK({ workerFactory: () => new Worker() });
}

export async function layoutRun(graph: LayoutGraph, previous?: Positions): Promise<Positions> {
  const key = previous ? "" : JSON.stringify(graph);
  const cached = key ? known.get(key) : undefined;
  if (cached) return cached;
  engine ??= engineLoad();
  const found = await layout(await engine, graph, previous);
  if (key) known.set(key, found);
  return found;
}
