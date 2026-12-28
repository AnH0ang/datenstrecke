import { expect, test } from "vitest";

import { linkRead } from "./links";

test("a link to a flow file leads to the flow, or to a node in it", () => {
  expect(linkRead("flows/model.yaml")).toEqual({ kind: "flow", flow: "flows/model.yaml" });
  expect(linkRead("./flows/model.yaml#churn_scores")).toEqual({ kind: "node", name: "churn_scores" });
  expect(linkRead("/flows/monthly%20report.yml")).toEqual({ kind: "flow", flow: "flows/monthly report.yml" });
});

test("any other link is a file of the repository", () => {
  expect(linkRead("steps/features.py#L3")).toEqual({ kind: "file", path: "steps/features.py" });
  expect(linkRead("docs/data.md")).toEqual({ kind: "file", path: "docs/data.md" });
});

test("a link out of the repository leads nowhere", () => {
  for (const href of ["", "#headline", "../other/README.md", "flows/../../x", "%E0%A4%A"]) {
    expect(linkRead(href)).toBeNull();
  }
});
