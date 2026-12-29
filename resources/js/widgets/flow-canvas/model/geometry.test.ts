import { expect, test } from "vitest";

import { GRID } from "@/shared/lib/layout";

import type { CanvasCard, CanvasPort } from "./types";

import { handlesOf, sizeOf } from "./geometry";

const port = (name: string): CanvasPort => ({ port: name, kind: "table", wired: true, required: true });
const card = (more: Partial<CanvasCard>): CanvasCard => ({
  id: "a",
  title: "a",
  type: "query",
  detail: "",
  state: "",
  reason: "",
  tone: "neutral",
  role: "transform",
  ...more,
});

test("every handle and every size is on the grid, so that wires can be straight", () => {
  const cards = [
    card({ role: "dataset" }),
    card({ look: "stub" }),
    card({ look: "box" }),
    card({ inputs: [port("data")], outputs: [port("data")] }),
    ...[1, 2, 3, 4, 5].map((count) =>
      card({ inputs: Array.from({ length: count }, (_, at) => port(`p${at}`)), outputs: [port("data")] }),
    ),
  ];
  for (const one of cards) {
    const { width, height } = sizeOf(one);
    expect([width % GRID, height % GRID]).toEqual([0, 0]);
    for (const vertical of [false, true]) {
      const { inputs, outputs } = handlesOf(one, vertical);
      for (const { at } of [...inputs, ...outputs]) expect(at % GRID).toBe(0);
      expect(new Set(inputs.map(({ at }) => at)).size).toBe(inputs.length);
    }
  }
});
