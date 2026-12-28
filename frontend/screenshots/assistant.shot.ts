import { answersPlay, calls, says } from "../e2e/answers";
import { post } from "../e2e/project";
import { expect, PROJECT, test, UNBUILT } from "./fixtures";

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

// The answers are played, so nothing is sent to this address.
const MODEL = { type: "openai", model: "gpt", base_url: "https://models.example.com/v1", api_key: "unused" };

test("the assistant", async ({ open, page, shot }) => {
  expect((await post(page.request, `/projects/${PROJECT}/language-models/gpt`, MODEL)).status).toBe(200);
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
  await post(page.request, `/projects/${PROJECT}/language-models/gpt/delete`);
});

const GROUPED = `
transforms:
  summarize_activity:
    type: query
    inputs: {data: events}
    outputs: {data: activity}
    ops:
      - filter: ts >= \${params.train_start}
      - group_by:
          by: [customer_id]
          agg:
            n_events: COUNT(*)
            n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
            spend: SUM(amount)
            last_seen: MAX(ts)
`;

test("a failed run is explained", async ({ open, page, shot }) => {
  expect((await post(page.request, `/projects/${UNBUILT}/language-models/gpt`, MODEL)).status).toBe(200);
  await answersPlay(page, [
    calls("nodes_set", { yaml: GROUPED, flow: "flows/features.yaml" }),
    says(
      "`features` has several rows for the same customer. `summarize_activity` groups by customer **and** kind of event, so `activity` has a row for each kind, and `join_features` repeats the customer for each of them.\n\nI group by `customer_id` alone again. Save the flow and build it to see whether `features` passes now.",
    ),
  ]);
  await open("/runs", "events-by-kind", UNBUILT);
  await page.getByRole("table").getByRole("link").first().click();
  await page.getByRole("button", { name: "Explain", exact: true }).first().click();
  const pane = page.getByRole("region", { name: "Assistant" });
  await expect(pane.getByText("1 change")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await shot("assistant-explains", page.getByRole("button", { name: "Check passed" }));
  await post(page.request, `/projects/${UNBUILT}/language-models/gpt/delete`);
});
