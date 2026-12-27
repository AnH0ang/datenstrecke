import { expect, type Page, test } from "@playwright/test";

import { branch, PROJECT } from "./project";

/** The card of a dataset or of a transform. */
const card = (page: Page, name: string) => page.locator(`.react-flow__node[data-id="${name}"]`);
/** A wire between a dataset and a transform. Its id ends with the port of the transform. */
const edge = (page: Page, source: string, target: string) =>
  page.locator(`.react-flow__edge[data-id^="${source}>${target}:"]`);

async function open(page: Page, name: string, flow = "features") {
  await page.goto(`/projects/${PROJECT}?env=${name}&flow=flows/${flow}.yaml`);
  await expect(card(page, "features")).toBeVisible();
}

test("add, connect, delete, undo, save and build", async ({ page, request }) => {
  await branch(request, "editor");
  await open(page, "editor");

  // Add a transform that reads nothing yet. It comes with the dataset that it writes, and the check says
  // that its input is missing.
  await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("menuitem", { name: /^query/ }).click();
  await expect(card(page, "prepare").locator("[data-role=transform]")).toBeVisible();
  await expect(card(page, "prepared").locator("[data-role=dataset]")).toBeVisible();
  await expect(edge(page, "prepare", "prepared")).toHaveCount(1);
  await expect(page.getByRole("button", { name: /problem/ })).toBeVisible();

  // Connect it by dragging from the dataset activity onto the transform. The wire goes to its free input
  // port. A port takes the pointer only while a wire is dragged, so the drop is on the card.
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await page.waitForTimeout(400);
  await card(page, "activity").locator(".react-flow__handle.source").dragTo(card(page, "prepare"));
  await expect(edge(page, "activity", "prepare")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();

  // Delete it with the keyboard, and take that back. A transform and what it writes go together.
  await card(page, "prepare").click();
  await page.keyboard.press("Delete");
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(card(page, "prepare")).toHaveCount(0);
  await expect(card(page, "prepared")).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(card(page, "prepare")).toBeVisible();
  await expect(card(page, "prepared")).toBeVisible();
  await expect(edge(page, "activity", "prepare")).toHaveCount(1);

  // Save one commit.
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByLabel("Message").fill("Add a query");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // Build it. The plan lists the step with what it writes, and the result shows on the dataset.
  await card(page, "prepare").click({ button: "right" });
  await page
    .getByRole("menuitem", { name: /^Build/ })
    .first()
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("cell", { name: /^prepare\s*writes prepared$/ })).toBeVisible();
  await dialog.getByRole("button", { name: /^Build \d+ steps?$/ }).click();
  // A card shows its state only when it is large enough. Its label has the state at every zoom.
  await expect(card(page, "prepared").locator("[data-role=dataset]")).toHaveAttribute("aria-label", /Built/, {
    timeout: 60_000,
  });
});

test("the query builder adds steps from a column and shows their rows", async ({ page, request }) => {
  await branch(request, "builder");
  // The query builder edits a transform: the one that writes the dataset features.
  await page.goto(`/projects/${PROJECT}/edit/join_features?env=builder`);
  await page.getByRole("button", { name: "Steps for n_events" }).click();
  await page.getByRole("menuitem", { name: "Filter rows" }).click();
  const condition = page.getByRole("textbox", { name: "Condition" });
  await condition.fill("n_events > 30");
  await condition.press("Tab");
  await expect(page.getByText("Step 4 ·")).toBeVisible();
  await expect(page.getByText(/^Sample/)).toBeVisible();

  // The text changes by exactly one line.
  await page.getByRole("tab", { name: "YAML" }).click();
  await expect(page.getByText("- join: {with: activity, on: [customer_id], how: left}")).toBeVisible();
  // The editor draws only the lines in view. How far one turn of the wheel goes depends on the platform.
  await page.locator(".monaco-editor").hover();
  await expect(async () => {
    await page.mouse.wheel(0, 60);
    await expect(page.getByText("- filter: n_events > 30")).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 15_000 });
});

test("the graph and the text stay in step", async ({ page, request }) => {
  await branch(request, "text");
  await open(page, "text");
  await page.getByRole("radio", { name: "YAML" }).click();
  await page.locator(".monaco-editor").first().click();
  // To the end of the file. The device of the tests is a Windows one, so the editor waits for Ctrl on a Mac too.
  await page.keyboard.press("Control+a");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.insertText("\n  twice");
  // Half a line is no valid YAML. The graph stays as it was.
  await expect(page.getByText(/Syntax error on line/)).toBeVisible();
  await expect(card(page, "features")).toBeVisible();
  // The file ends with its transforms, so this is one more of them. It is written on one line, so that the
  // indentation of the editor plays no part. The dataset that it writes needs no entry.
  await page.keyboard.insertText(": {type: query, inputs: {data: features}, outputs: {data: features_twice}, ops: []}");
  await expect(card(page, "twice").locator("[data-role=transform]")).toBeVisible();
  await expect(card(page, "features_twice").locator("[data-role=dataset]")).toBeVisible();
  await expect(edge(page, "features", "twice")).toHaveCount(1);
  await expect(edge(page, "twice", "features_twice")).toHaveCount(1);
});

test("main is read-only and leads to a branch", async ({ page }) => {
  await open(page, "prod");
  await expect(page.getByText("main is read-only")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0);
  await page.getByRole("button", { name: "Edit on a branch" }).click();
  await page.getByLabel("Name").fill("from-main");
  await page.getByRole("button", { name: "Create branch" }).click();
  await expect(page).toHaveURL(/env=from-main/);
  await expect(page.getByText("main is read-only")).toHaveCount(0);
});

test("the command bar finds datasets, transforms and pages by their words", async ({ page }) => {
  await open(page, "prod");
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("feat");
  await expect(page.getByRole("option", { name: /^features_binned/ })).toBeVisible();
  await expect(page.getByRole("option", { name: /^join_features/ })).toBeVisible();
  await expect(page.getByRole("option", { name: /Fit the graph/ })).toHaveCount(0);
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("trigg");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/triggers\?env=prod/);
});

test("a click on a python transform opens its code, which runs before it is saved", async ({ page, request }) => {
  await branch(request, "python");
  await open(page, "python");

  // Add one after a dataset. It opens with a function that reads the dataset.
  await card(page, "features").click();
  await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("menuitem", { name: /^python/ }).click();
  const inspector = page.getByRole("complementary", { name: "Inspector" });
  await expect(inspector.getByRole("tab", { name: "Code" })).toHaveAttribute("aria-selected", "true");
  await expect(inspector.getByText("def run_features(features: pl.LazyFrame)")).toBeVisible();
  await expect(edge(page, "features", "run_features")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();

  // Another dataset on the transform is another argument of the function.
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await page.waitForTimeout(400);
  await card(page, "activity").locator(".react-flow__handle.source").dragTo(card(page, "run_features"));
  await expect(edge(page, "activity", "run_features")).toHaveCount(1);
  await card(page, "run_features").click();
  await expect(inspector.getByText("activity: pl.LazyFrame")).toBeVisible();

  // The full editor. The error of a line stands below the code, and the code runs only when it is asked to.
  await inspector.getByRole("link", { name: "Full editor" }).click();
  // Until then the editor of the inspector is still there, and would take the keys.
  await expect(page.getByRole("button", { name: /^Run/ })).toBeVisible();
  const code = (result: string) => `import polars as pl


def busy(features: pl.LazyFrame, activity: pl.LazyFrame) -> pl.LazyFrame:
    return ${result}`;
  const write = async (text: string) => {
    await page.locator(".monaco-editor").click();
    await page.keyboard.press("Control+a");
    await page.keyboard.press("Delete");
    await page.keyboard.insertText(text);
  };
  await write(code("features.filtre(pl.col('n_events') > 30)"));
  await expect(page.getByText("Line 5: AttributeError: 'LazyFrame' object has no attribute 'filtre'")).toBeVisible();
  await write(code("features.filter(pl.col('n_events') > 30).select('customer_id', busy=pl.lit(True))"));
  await expect(page.getByText(/^Line \d+:/)).toHaveCount(0);
  await page.getByRole("button", { name: /^Run/ }).click();
  await expect(page.getByText(/^Sample · first \d+ rows, 2 columns/)).toBeVisible();

  // It is saved with the flow.
  await page.getByRole("link", { name: "Done" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.reload();
  await card(page, "run_features").click();
  await expect(inspector.getByText("def busy")).toBeVisible();
});
