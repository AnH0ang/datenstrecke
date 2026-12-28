import type { Page } from "@playwright/test";

import { post } from "../e2e/project";
import { BIKES, BRANCH, expect, resize, test, UNBUILT } from "./fixtures";

/** The card of a dataset or of a transform. */
const card = (page: Page, name: string) => page.locator(`.react-flow__node[data-id="${name}"]`);
const inspector = (page: Page) => page.getByRole("complementary", { name: "Inspector" });
/** Puts a field at the top of the inspector, with some space above its label. */
const scrollTo = async (page: Page, label: string) => {
  const field = inspector(page).locator("label, legend", { hasText: label }).first();
  await field.evaluate((item) => {
    item.style.scrollMarginTop = "16px";
    item.scrollIntoView();
  });
};

test("build plan", async ({ open, page, shot }) => {
  await open("", BRANCH, UNBUILT);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  await page.getByRole("button", { name: "Build", exact: true }).click();
  // Nothing is built yet, so every step of the plan has work to do.
  await shot("build-plan", page.getByRole("button", { name: /^Build \d+ steps$/ }));
});

const TRIP = { trip_id: 90211, bike_id: 17, from_station: 4, started_at: "2026-12-20T08:12:00", minutes: 14 };
/** What a web service says that does not exist. */
const ANSWER = {
  status: 200,
  reason: "OK",
  seconds: 0.31,
  size: 13_482,
  address: "https://api.city.example/v1/trips?since=2026-12-20&per_page=100",
  rows: 100,
  columns: Object.keys(TRIP).map((name) => ({ name, type: name === "started_at" ? "String" : "Int64" })),
  lists: [
    { path: "data.items", rows: 100 },
    { path: "warnings", rows: 0 },
  ],
  next: "",
  error: "",
  text: `${JSON.stringify({ data: { items: [TRIP] }, meta: { next: "c2_90311" }, warnings: [] }, null, 2)}\n`,
};

test("web service", async ({ open, page, shot }) => {
  const service = { type: "rest", url: "https://api.city.example/v1", sign_in: "none" };
  const connection = { description: "Trips of the city", prod: service, dev: service };
  expect((await post(page.request, `/projects/${BIKES}/connections/city`, connection)).status).toBe(200);
  await page.route("**/connections/city/request?*", (route) => route.fulfill({ json: ANSWER }));
  // The check would ask the service for the columns. So it goes on saying what it said before the edit.
  let checked: string | undefined;
  await page.route(`**/projects/${BIKES}/check?*`, async (route) => {
    checked ??= await (await route.fetch()).text();
    await route.fulfill({ contentType: "application/json", body: checked });
  });
  await open("", BRANCH, BIKES);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  // In a flow of its own, the dataset is large enough to read.
  await page.getByRole("button", { name: "New flow" }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("live");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("option", { name: /^dataset/ }).click();
  await inspector(page).getByRole("button", { name: "data", exact: true }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("trips_today");
  await page.keyboard.press("Enter");
  await inspector(page).getByLabel("Connection").click();
  await page.getByRole("option", { name: /^city/ }).click();
  await inspector(page).getByLabel("Address").fill("trips");
  for (const [name, value] of Object.entries({ since: "${run.date}", per_page: "100" })) {
    await inspector(page).getByRole("button", { name: "Add a parameter" }).click();
    await inspector(page).getByLabel("Name of the parameter").last().fill(name);
    await inspector(page).getByLabel("Name of the parameter").last().press("Tab");
    await inspector(page).getByLabel(`Value of ${name}`).fill(value);
    await inspector(page).getByLabel(`Value of ${name}`).press("Tab");
  }
  await inspector(page).getByRole("button", { name: "Try it" }).click();
  await inspector(page)
    .getByRole("button", { name: /^data\.items/ })
    .click();
  // High enough for the answer below the form.
  await resize(page, 1180);
  await scrollTo(page, "Connection");
  await shot("web-service", inspector(page).getByText("100 rows with 5 columns"));
  await post(page.request, `/projects/${BIKES}/connections/city/delete`);
});

test.describe("canvas", () => {
  test.beforeEach(async ({ open, page }) => {
    await open("");
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  });

  test("selected dataset", async ({ page, shot }) => {
    await card(page, "features").click();
    await shot("flow-canvas", inspector(page).getByRole("tab", { name: "Settings" }));

    await inspector(page).getByRole("tab", { name: "Checks" }).click();
    // Higher than the other pictures, so that the last results are on it.
    await resize(page, 1130);
    await shot("node-checks", inspector(page).getByRole("button", { name: "Add check" }));
    await resize(page);

    await page.keyboard.press("ControlOrMeta+k");
    await shot("command-bar", page.getByRole("option", { name: "Preview the selection" }));
  });

  test("add a transform after a dataset", async ({ page, shot }) => {
    await page.getByRole("button", { name: "Add a transform after features", exact: true }).click();
    await shot("add-after", page.getByRole("tab", { name: "Suggested" }));
  });

  test("add menu", async ({ page, shot }) => {
    await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
    await shot("add-node", page.getByRole("option", { name: /^dataset/ }));
  });

  test("a join as a node", async ({ page, shot }) => {
    await page.getByRole("button", { name: "Add a transform after customers", exact: true }).click();
    await page.getByRole("tab", { name: "Combine" }).click();
    await page
      .getByRole("option", { name: /^join\b/ })
      .first()
      .click();
    await inspector(page).getByRole("combobox").filter({ hasText: "Choose a table" }).click();
    await page
      .getByRole("option", { name: /^activity\b/ })
      .first()
      .click();
    await inspector(page).getByRole("button", { name: "customer_id", exact: true }).click();
    await inspector(page).getByRole("button", { name: "Add a condition" }).click();
    for (const [side, column] of [
      ["Column here", /^signup_date/],
      ["Operator", /^is on or before/],
      ["Column there", /^last_seen/],
    ] as const) {
      await inspector(page).getByLabel(side).click();
      await page.getByRole("option", { name: column }).click();
    }
    await inspector(page).getByRole("switch", { name: "Send the ones from here to a dataset of their own" }).click();
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
    await scrollTo(page, "Key columns");
    await page.getByRole("button", { name: "Fit the graph" }).click();
    await shot("join-node", inspector(page).getByText("customers_unmatched").first());
  });

  test("typed table", async ({ page, shot }) => {
    await page.evaluate(() => {
      const data = new DataTransfer();
      data.setData(
        "text/plain",
        "plan\tprice\tsince\nbasic\t9.5\t2024-01-01\nplus\t19\t2024-01-01\npro\t49\t2025-06-01",
      );
      const paste = { clipboardData: data, bubbles: true, cancelable: true };
      document.body.dispatchEvent(new ClipboardEvent("paste", paste));
    });
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Name", { exact: true }).fill("plan_prices");
    await shot("typed-table", dialog.getByRole("button", { name: "Add the table" }));
  });

  test("rename a column", async ({ page, shot }) => {
    await card(page, "features").click();
    await inspector(page).getByRole("tab", { name: "Schema" }).click();
    await inspector(page).getByRole("button", { name: "tenure_days", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("New name").fill("days_as_customer");
    await shot("column-rename", dialog.getByRole("button", { name: /^Replace \d+ places$/ }));
  });

  test("notes, hidden and disabled", async ({ page, shot }) => {
    await card(page, "churn_by_plan").click();
    await page.keyboard.press("d");
    await card(page, "features_binned").click();
    await page.keyboard.press("]");
    await page.keyboard.press("n");
    await page
      .getByLabel("Text of the note")
      .fill("The model reads this one.\nAsk the retention team before you change the bins.");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Close the pane" }).click();
    await page.getByRole("button", { name: "Fit the graph" }).click();
    await page.locator("[data-canvas] .react-flow__pane").click({ position: { x: 20, y: 300 } });
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
    await shot("canvas-views", page.getByRole("button", { name: /^Show the \d+ nodes after features_binned$/ }));
  });

  test("suggested checks", async ({ page, shot }) => {
    await card(page, "activity").click();
    await inspector(page).getByRole("tab", { name: "Checks" }).click();
    await shot("check-suggestions", inspector(page).getByRole("button", { name: /^Add all/ }));
  });

  test("the features of a model", async ({ page, shot }) => {
    await card(page, "train_churn").click();
    await inspector(page).getByRole("button", { name: "Set up every column" }).click();
    const dialog = page.getByRole("dialog");
    const choose = async (field: string, option: RegExp) => {
      await dialog.getByRole("combobox", { name: field }).click();
      await page.getByRole("option", { name: option }).click();
    };
    await choose("Becomes: country", /^Average of the target/);
    await choose("Missing values: days_since_seen", /^Mean/);
    await dialog.getByRole("button", { name: "Say whether days_since_seen was missing" }).click();
    await choose("Scale: spend", /^Standard/);
    await shot("feature-table", dialog.getByText("Changed"));
  });

  test("save", async ({ page, shot }) => {
    await card(page, "churn_by_plan").click();
    const description = inspector(page).getByLabel("Description");
    await description.fill("Churn rate per plan, for the weekly report.");
    // The form takes an edit when the field loses the focus.
    await description.press("Tab");
    await page.getByRole("button", { name: /^Save/ }).click();
    await page.getByLabel("Message").fill("Describe churn_by_plan");
    await shot("save-dialog", page.getByRole("dialog"));
  });
});
