import { type APIRequestContext, expect, test } from "@playwright/test";

import { answersPlay, calls, says } from "./answers";
import { branch, branchFailed, post, PROJECT } from "./project";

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
  await post(request, `/projects/${PROJECT}/language-models/play/delete`);
});

/** The model that the answers below are played for. It is asked nothing. */
const model = (request: APIRequestContext, name: string) =>
  post(request, `/projects/${PROJECT}/language-models/${name}`, {
    type: "openai",
    model: "none",
    base_url: "http://localhost:9/v1",
  });

test("a failed build is explained, and the change lands on the canvas", async ({ page, request }) => {
  test.setTimeout(240_000);
  await model(request, "explains");
  // Two rows for one customer, which the check of the dataset refuses.
  const run = await branchFailed(request, "explained", "features", "by: [customer_id]", "by: [customer_id, kind]");
  const asked: string[] = [];
  page.on("request", (sent) => {
    if (sent.url().endsWith("/answers")) asked.push(sent.postData() ?? "");
  });
  await answersPlay(page, [
    calls("nodes_set", { yaml: SPEND, flow: "flows/features.yaml" }),
    says("`features` has a customer twice."),
  ]);
  await page.goto(`/projects/${PROJECT}/runs/${run}?env=explained`);
  await page.getByRole("button", { name: "Explain", exact: true }).first().click();
  const pane = page.getByRole("region", { name: "Assistant" });
  await expect(pane.getByText(`failed in run ${run.slice(-6)}`)).toBeVisible();
  await expect(pane.getByText("2 changes")).toBeVisible({ timeout: 60_000 });
  // The model was told what failed, and nothing of the log, because it may not see rows.
  expect(asked[0]).toContain("rows repeat an earlier key");
  expect(asked[0]).toContain("Not given, because rows may not be sent");
  await pane.getByRole("button", { name: "Undo" }).click();
  await expect(pane.getByText("Undone")).toBeVisible();
  await post(request, `/projects/${PROJECT}/language-models/explains/delete`);
});

test("descriptions are read one by one before they are in the flow", async ({ page, request }) => {
  await model(request, "describes");
  await branch(request, "described");
  const events = {
    node: "events",
    description: "What customers did",
    columns: { kind: "A guess", amount: "In euros" },
  };
  await answersPlay(page, [calls("descriptions_propose", { descriptions: [events] }), says("They are in the flow.")]);
  await page.goto(`/projects/${PROJECT}?env=described&node=events&tab=schema`);
  await page.getByRole("button", { name: "Describe", exact: true }).click({ timeout: 60_000 });
  const review = page.getByRole("form", { name: "Proposed descriptions" });
  await review.getByRole("textbox", { name: "Description of events.amount" }).fill("The price in euros");
  await review.getByRole("checkbox", { name: "Take the description of events.kind" }).click();
  await review.getByRole("button", { name: "Accept 2 of 3" }).click();
  await expect(page.getByText("They are in the flow.")).toBeVisible();
  await page.getByRole("radio", { name: "Inspector" }).click();
  await expect(page.getByRole("textbox", { name: "Description of amount" })).toHaveValue("The price in euros");
  await expect(page.getByRole("textbox", { name: "Description of kind" })).toHaveValue("");
  await post(request, `/projects/${PROJECT}/language-models/describes/delete`);
});

test("another chat is opened, renamed and deleted", async ({ page, request }) => {
  await model(request, "talks");
  const at = new Date().toISOString();
  const chat = (id: string, title: string) => ({ id, title, created_at: at, updated_at: at });
  let chats = [
    chat("0198c0de-0000-7000-8000-000000000001", "Explain this flow"),
    chat("0198c0de-0000-7000-8000-000000000002", "Add a filter"),
  ];
  const messages = [
    { id: "m1", role: "user", parts: [{ type: "text", text: "Add a filter" }] },
    { id: "m2", role: "assistant", parts: [{ type: "text", text: "Which rows do you need?" }] },
  ];
  // Played as well, because only an answer of a model makes a chat.
  await page.route(/\/conversations(\?.*)?$/, (route) => route.fulfill({ json: { next: null, results: chats } }));
  await page.route("**/conversations/latest", (route) => route.fulfill({ json: { id: null, messages: [] } }));
  await page.route(/\/conversations\/[^/]+$/, (route) => route.fulfill({ json: { ...chats[1], messages } }));
  await page.route("**/conversations/*/update", (route) => {
    const { title } = route.request().postDataJSON() as { title: string };
    chats = chats.map((item, index) => (index ? { ...item, title } : item));
    return route.fulfill({ json: { id: chats[1]?.id, title } });
  });
  await page.route("**/conversations/*/delete", (route) => {
    chats = chats.slice(0, 1);
    return route.fulfill({ json: { deleted: true } });
  });
  await page.goto(`/projects/${PROJECT}?env=prod`);
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  await page.getByRole("button", { name: "Chats" }).click();
  await page.getByRole("button", { name: /^Add a filter/ }).click();
  await expect(page.getByText("Which rows do you need?")).toBeVisible();
  await page.getByRole("button", { name: "Chats" }).click();
  const row = page.getByRole("listitem").filter({ hasText: "Add a filter" });
  await row.getByRole("button", { name: "Rename" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Filters");
  await page.getByRole("dialog").getByRole("button", { name: "Rename" }).click();
  await page.getByRole("listitem").filter({ hasText: "Filters" }).getByRole("button", { name: "Delete" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Filters" })).toHaveCount(0);
  await page.getByRole("button", { name: "Back to the chat" }).click();
  await expect(page.getByText("Which rows do you need?")).toHaveCount(0);
  await post(request, `/projects/${PROJECT}/language-models/talks/delete`);
});
