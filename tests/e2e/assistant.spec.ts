import { expect, test } from "@playwright/test";

import { answersPlay, calls, says } from "./answers";
import { branch, PROJECT, send } from "./project";

const SPEND = `
transforms:
  sum_spend:
    type: query
    inputs: {data: events}
    outputs: {data: spend}
    ops:
      - group_by: {by: [customer_id], agg: {spent: SUM(amount)}}
`;

test("connect a model, let the assistant change the flow, and undo it", async ({ page, request }) => {
  await branch(request, "assistant");
  await page.goto(`/projects/${PROJECT}/settings/assistant?env=assistant`);
  await page.getByRole("button", { name: "Connect a model" }).first().click();
  await page.getByLabel("Name", { exact: true }).fill("play");
  await page.getByLabel("Address").fill("http://localhost:9/v1");
  await page.getByLabel("Model", { exact: true }).fill("none");
  await page.getByRole("button", { name: "Save and test" }).click();
  // Nobody listens at this address, and the test says so.
  await expect(page.getByText("Failed", { exact: true })).toBeVisible({ timeout: 30_000 });

  await answersPlay(page, [
    calls("nodes_set", { yaml: SPEND, flow: "flows/features.yaml" }),
    says("`spend` has what each customer spent."),
  ]);
  await page.goto(`/projects/${PROJECT}?env=assistant&flow=flows/features.yaml`);
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  const pane = page.getByRole("region", { name: "Assistant" });
  const field = pane.getByLabel("Message to the assistant");
  // An @ offers the names of the flow.
  await field.fill("Sum up the amounts in @eve");
  await page.getByRole("option", { name: "events" }).click();
  await expect(field).toHaveValue("Sum up the amounts in `events` ");
  await field.press("Enter");

  await expect(pane.getByText("2 changes")).toBeVisible({ timeout: 60_000 });
  const card = page.locator('.react-flow__node[data-id="spend"]');
  await expect(card).toBeVisible();
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();

  await pane.getByRole("button", { name: "Undo" }).click();
  await expect(card).toHaveCount(0);
  await expect(pane.getByText("Undone")).toBeVisible();

  // Python code runs on a worker with every check, so it waits for a yes.
  const code = "def double(events):\n    return events";
  const doubled = { type: "python", inputs: { events: "events" }, outputs: { data: "doubled" }, code };
  const yaml = JSON.stringify({ transforms: { double: doubled } });
  await answersPlay(page, [calls("nodes_set", { yaml }), says("Then without code."), calls("nodes_set", { yaml })]);
  await field.fill("Double them");
  await field.press("Enter");
  await expect(pane.getByText("def double(events):")).toBeVisible();
  await pane.getByRole("button", { name: "Don't allow" }).click();
  await expect(pane.getByText("Then without code.")).toBeVisible();
  const doubledCard = page.locator('.react-flow__node[data-id="doubled"]');
  await expect(doubledCard).toHaveCount(0);
  await field.fill("With code, please");
  await field.press("Enter");
  await pane.getByRole("button", { name: "Allow", exact: true }).click();
  await expect(doubledCard).toBeVisible();

  // main is read-only, so the assistant only answers there.
  await page.goto(`/projects/${PROJECT}?env=prod`);
  await expect(pane.getByRole("radio", { name: "Build" })).toBeDisabled();
  await send(request, "DELETE", `/projects/${PROJECT}/language-models/play`);
});
