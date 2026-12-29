import { expect, test } from "vitest";

import { requestAgain, valuesFit } from "./request";

const PARAMS = {
  start: { type: "date", default: "2026-01-01" },
  limit: { type: "int", default: 10 },
  strict: { type: "bool", default: false },
  region: { type: "string", default: "" },
};

test("a build again asks for what the run was started with", () => {
  const run = { targets: ["totals"], params: { limit: 5 }, run_date: "2026-12-24", force: true };
  expect(requestAgain(run)).toEqual({
    targets: ["totals"],
    settings: { params: { limit: 5 }, day: "2026-12-24", force: true },
  });
});

test("values fill the fields as text, whoever has started the run", () => {
  const given = { start: "2026-06-01", limit: 5, strict: "True", region: "north" };
  expect(valuesFit(PARAMS, given)).toEqual({
    fitting: { start: "2026-06-01", limit: "5", strict: "true", region: "north" },
    left: [],
  });
});

test("a value is left out when its parameter is gone or has another type now", () => {
  expect(valuesFit(PARAMS, { gone: 1, limit: "many", start: "soon", strict: "2", region: "7" })).toEqual({
    fitting: { region: "7" },
    left: ["gone=1", "limit=many", "start=soon", "strict=2"],
  });
});
