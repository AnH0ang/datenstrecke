import { expect, it } from "vitest";

import { nestedText } from "./arrow";

it("shows a list of structs in one line", () => {
  const reasons = [
    { feature: "spend", value: "5.0", effect: 0.31234 },
    { feature: "plan", value: null, effect: -0.02 },
  ];
  expect(nestedText(reasons)).toBe("spend 5.0 0.312, plan null -0.02");
  expect(nestedText(["brake", "chain"])).toBe("brake, chain");
  expect(nestedText([])).toBe("");
});
