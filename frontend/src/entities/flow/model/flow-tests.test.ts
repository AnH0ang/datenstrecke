import { expect, test } from "vitest";

import { flowTestsAdd, flowTestsRead } from "./flow-tests";

const FILE = `# Paths are relative to this folder.
sums:
  transform: sum_up
  inputs: {data: fixtures/in.csv}   # two rows
  expect: {data: fixtures/out.csv}
`;
const refunds = {
  name: "refunds_are_left_out",
  about: "A refund would lower the sales",
  transform: "sum_up",
  inputs: { data: "fixtures/refunds_data.csv" },
  expect: { data: "fixtures/refunds_expected.csv" },
};

test("a new test stands at the end, and nothing else of the file changes", () => {
  const text = flowTestsAdd(FILE, [refunds]);
  expect(text).toBe(`${FILE}
# A refund would lower the sales
refunds_are_left_out:
  transform: sum_up
  inputs: {data: fixtures/refunds_data.csv}
  expect: {data: fixtures/refunds_expected.csv}
`);
  expect(flowTestsRead(text ?? "").map((item) => item.name)).toEqual(["sums", "refunds_are_left_out"]);
});

test("the first test of a file needs no other, and a broken file stays as it is", () => {
  for (const empty of ["", "{}\n"]) expect(flowTestsRead(flowTestsAdd(empty, [refunds]) ?? "")).toHaveLength(1);
  expect(flowTestsAdd("sums: [", [refunds])).toBeNull();
  expect(flowTestsRead("sums: [")).toEqual([]);
});
