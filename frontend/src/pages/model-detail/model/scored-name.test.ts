import { expect, test } from "vitest";

import { scoredName } from "./scored-name";

test("a file with predictions is named after the one that was uploaded", () => {
  expect(scoredName("customers.csv")).toBe("customers-scored.csv");
  expect(scoredName("Q4 v1.2.XLSX")).toBe("Q4 v1.2-scored.xlsx");
});
