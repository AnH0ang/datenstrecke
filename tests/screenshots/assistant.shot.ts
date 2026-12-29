import { answersPlay, calls, says } from "../e2e/answers";
import { send } from "../e2e/project";
import { expect, PROJECT, test } from "./fixtures";

const SPEND = `
transforms:
  sum_spend:
    type: query
    inputs: {data: events}
    outputs: {data: spend_by_customer}
    ops:
      - filter: kind = 'purchase'
      - group_by: {by: [customer_id], agg: {purchases: COUNT(*), spend: SUM(amount)}}
datasets:
  spend_by_customer:
    checks: [{unique: [customer_id]}]
`;

test("the assistant", async ({ open, page, shot }) => {
  // The answers are played, so nothing is sent to this address.
  const model = { type: "openai", model: "gpt", base_url: "https://models.example.com/v1", api_key: "unused" };
  expect((await send(page.request, "PUT", `/projects/${PROJECT}/language-models/gpt`, model)).status).toBe(200);
  await answersPlay(page, [
    calls("flow_get", {}),
    calls("dataset_get", { name: "events" }),
    calls("nodes_set", { yaml: SPEND, flow: "flows/features.yaml" }),
    says(
      "`spend_by_customer` has the number of purchases and their sum for each customer, from `events`. A check makes sure that every customer is there once.\n\nCustomers without a purchase are not in it. Should they be there with 0?",
    ),
  ]);
  await open("");
  await page.goto(`${page.url()}&flow=flows/features.yaml`);
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  const pane = page.getByRole("region", { name: "Assistant" });
  await pane.getByLabel("Message to the assistant").fill("How much did each customer spend? Count purchases only");
  await page.keyboard.press("Enter");
  await expect(pane.getByText("2 changes")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await shot("assistant", page.getByRole("button", { name: "Check passed" }));
  await send(page.request, "DELETE", `/projects/${PROJECT}/language-models/gpt`);
});
