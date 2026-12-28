import { expect, type Locator, type Page, test } from "@playwright/test";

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
  await page.getByRole("option", { name: /^query/ }).click();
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

test("the port of a dataset adds a transform, with a click or with a wire that is let go", async ({
  page,
  request,
}) => {
  await branch(request, "port");
  await open(page, "port");
  const picker = page.getByRole("dialog", { name: "Add a transform" });
  const port = (name: string) => page.getByRole("button", { name: `Add a transform after ${name}`, exact: true });

  // A click offers a few choices. A text searches all of them, also by what they are for.
  await port("features").click();
  await expect(picker.getByRole("option")).toHaveCount(4);
  await page.keyboard.type("duplicates");
  await expect(picker.getByRole("option")).toHaveText([/^unique/]);
  await picker.getByRole("combobox").fill("prepare");
  await expect(picker.getByRole("option")).toHaveText([/^query/]);
  await page.keyboard.press("Enter");
  await expect(edge(page, "features", "prepare_features")).toHaveCount(1);
  await expect(edge(page, "prepare_features", "features_prepared")).toHaveCount(1);
  await expect(picker).toHaveCount(0);

  // A wire that is let go on the empty canvas does the same there.
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await page.waitForTimeout(400);
  const from = await port("activity").boundingBox();
  const canvas = await page.locator("[data-canvas]").boundingBox();
  if (!from || !canvas) throw new Error("The canvas is not on the screen");
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(from.x + 60, canvas.y + 90, { steps: 5 });
  await page.mouse.move(from.x + 80, canvas.y + 80, { steps: 5 });
  await page.mouse.up();
  await expect(picker).toBeVisible();
  // Escape takes it back, and nothing was added.
  await page.keyboard.press("Escape");
  await expect(picker).toHaveCount(0);
  await expect(edge(page, "activity", "split_activity")).toHaveCount(0);

  await port("activity").click();
  await picker.getByRole("tab", { name: "Rows" }).click();
  await picker.getByRole("option", { name: /^split/ }).click();
  await expect(edge(page, "activity", "split_activity")).toHaveCount(1);
});

test("the form of a train_auto transform says what is compared and how it is measured", async ({ page, request }) => {
  await branch(request, "compare");
  await page.goto(`/projects/${PROJECT}?env=compare&flow=flows/model.yaml&node=churn_train`);
  await page.getByRole("button", { name: "Add a transform after churn_train", exact: true }).click();
  await page.keyboard.type("automl");
  await page
    .getByRole("dialog", { name: "Add a transform" })
    .getByRole("option", { name: /^train_auto/ })
    .click();
  const form = page.getByRole("complementary", { name: "Inspector" });
  const choose = async (field: Locator, option: string | RegExp) => {
    await field.click();
    await page.getByRole("option", { name: option }).click();
  };

  // The check knows the columns, and says that the target is missing.
  await expect(page.getByRole("button", { name: /problem/ })).toBeVisible({ timeout: 60_000 });
  await choose(form.getByLabel("Target"), /^churned/);
  // The algorithms of the preset are on. Taking one away makes the others a choice.
  await form.getByRole("radio", { name: /^Interpretable/ }).click();
  await expect(form.getByRole("button", { name: "Lasso" })).toHaveAttribute("aria-pressed", "true");
  await form.getByRole("button", { name: "Lasso" }).click();
  await form.getByRole("button", { name: "Change the search" }).click();
  await choose(form.getByRole("combobox").filter({ hasText: "Hold out a share" }), "Cross-validate in folds");
  await choose(form.getByRole("combobox").filter({ hasText: "Divide the rows at random" }), /^By key/);
  await form.getByRole("button", { name: "Add a key column" }).click();
  await page.getByRole("option", { name: /^customer_id/ }).click();
  await page.keyboard.press("Escape");
  // An interval belongs to a regression, so a classifier is not asked for one.
  await form.getByRole("button", { name: /^Weights, limits/ }).click();
  await expect(form.getByText("Prediction interval")).toHaveCount(0);
  await choose(form.getByLabel("Rare classes"), "Rows of rare classes count more");
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible({ timeout: 60_000 });

  await form.getByRole("tab", { name: "YAML" }).click();
  for (const line of [
    "preset: interpretable",
    "algorithms: [decision_tree, linear]",
    "trials: 20",
    "validation: {folds: 5, by: [customer_id]}",
    "balance: weights",
  ])
    await expect(form.getByText(line)).toBeVisible();
});

test("the form of a train_forecast transform says what the columns mean", async ({ page, request }) => {
  await branch(request, "ahead");
  await open(page, "ahead");
  const picker = page.getByRole("dialog", { name: "Add a transform" });
  const add = async (dataset: string, words: string, type: RegExp) => {
    await page.getByRole("button", { name: `Add a transform after ${dataset}`, exact: true }).click();
    await page.keyboard.type(words);
    await picker.getByRole("option", { name: type }).click();
  };
  await add("events", "time series", /^train_forecast/);
  const form = page.getByRole("complementary", { name: "Inspector" });
  const choose = async (field: Locator, option: string | RegExp) => {
    await field.click();
    await page.getByRole("option", { name: option }).click();
  };

  // Only a number can be forecast, and only a date or a time says when.
  await expect(page.getByRole("button", { name: /problem/ })).toBeVisible({ timeout: 60_000 });
  await choose(form.getByLabel("Target"), /^amount/);
  await choose(form.getByLabel("Date or time"), /^ts/);
  await form.getByLabel("One series for each").click();
  await expect(page.getByRole("option", { name: /^(amount|ts)/ })).toHaveCount(0);
  await page.getByRole("option", { name: /^kind/ }).click();
  await page.keyboard.press("Escape");
  await choose(form.getByLabel("One step is"), "day");
  await form.getByLabel("Holidays").click();
  await page.keyboard.type("DE");
  await page.getByRole("option", { name: /Germany/ }).click();
  await page.keyboard.press("Escape");
  await form.getByRole("radio", { name: /^Statistical/ }).click();
  await expect(form.getByRole("button", { name: "Croston" })).toHaveAttribute("aria-pressed", "true");
  await form.getByRole("button", { name: /^Weights, limits/ }).click();
  await choose(form.getByLabel("Several rows in one step"), "Their sum");
  await choose(form.getByLabel("Steps without a value"), /^Zero/);
  await form.getByRole("switch", { name: "Prediction interval" }).click();
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible({ timeout: 60_000 });
  await form.getByRole("tab", { name: "YAML" }).click();
  for (const line of [
    "time: ts",
    "horizon: 7",
    "series: [kind]",
    "every: day",
    "holidays: [DE]",
    "aggregate: sum",
    "missing: zero",
    "interval: null",
  ])
    await expect(form.getByText(line)).toBeVisible();

  // What reads the model goes on with its series, and does not score rows.
  await page.getByRole("button", { name: "Add a transform after events_forecast_model", exact: true }).click();
  await expect(picker.getByRole("option", { name: /^predict/ })).toHaveCount(0);
  await picker.getByRole("option", { name: /^forecast/ }).click();
  await expect(edge(page, "events_forecast_model", "forecast_events_forecast_model")).toHaveCount(1);
  await expect(form.getByText("inputs: {model: events_forecast_model}")).toBeVisible();
});

test("the query builder adds steps from a column and shows their rows", async ({ page, request }) => {
  await branch(request, "builder");
  // The query builder edits a transform: the one that writes the dataset features.
  await page.goto(`/projects/${PROJECT}/edit/join_features?env=builder`);
  await page.getByRole("button", { name: "Steps for n_events" }).click();
  await page.getByRole("menuitem", { name: "Filter rows" }).click();
  // It starts as n_events > 0, in a row of column, operator and value.
  await page.getByRole("group", { name: "Condition 1" }).getByRole("combobox").last().click();
  await page.getByPlaceholder("Search…").fill("30");
  await page.getByPlaceholder("Search…").press("Enter");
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

test("a join is a node of its own, with the form of the step", async ({ page, request }) => {
  await branch(request, "node");
  await open(page, "node");
  const inspector = page.getByRole("complementary", { name: "Inspector" });
  await page.getByRole("button", { name: "Add a transform after customers", exact: true }).click();
  await page.getByRole("dialog", { name: "Add a transform" }).getByRole("tab", { name: "Combine" }).click();
  await page
    .getByRole("option", { name: /^join\b/ })
    .first()
    .click();
  await expect(edge(page, "customers", "join_customers")).toHaveCount(1);

  // Its second table is an input like any other. Then the form knows which keys fit.
  await inspector.getByRole("combobox").filter({ hasText: "Choose a table" }).click();
  await page
    .getByRole("option", { name: /^activity\b/ })
    .first()
    .click();
  await expect(edge(page, "activity", "join_customers")).toHaveCount(1);
  await inspector.getByRole("button", { name: "customer_id", exact: true }).click();
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  await inspector.getByRole("switch", { name: "Send the ones from here to a dataset of their own" }).click();
  await expect(edge(page, "join_customers", "customers_unmatched")).toHaveCount(1);

  // The full editor shows the rows of each output.
  await inspector.getByRole("link", { name: "Open it with its rows" }).click();
  await expect(page.getByText(/^Sample/)).toBeVisible();
  await page.getByRole("radio", { name: "unmatched" }).click();
  await expect(page.getByRole("columnheader", { name: /customer_id/ })).toBeVisible();
});

test("a filter sends the other rows to a dataset of their own", async ({ page, request }) => {
  await branch(request, "rest");
  await page.goto(`/projects/${PROJECT}/edit/join_features?env=rest`);
  await page.getByRole("button", { name: "Steps for n_events" }).click();
  await page.getByRole("menuitem", { name: "Filter rows" }).click();
  await page.getByRole("switch", { name: "Send the other rows to a dataset of their own" }).click();
  await expect(page.getByText("into the dataset customers_rest")).toBeVisible();
  await expect(page.getByRole("radio", { name: "rest" })).toBeVisible();

  // The canvas shows it as another output of the transform, and deleting it there turns the switch off.
  await page.getByRole("link", { name: "Done" }).click();
  await expect(edge(page, "join_features", "customers_rest")).toHaveCount(1);
  await card(page, "customers_rest").click();
  await page.keyboard.press("Delete");
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(card(page, "customers_rest")).toHaveCount(0);
  await expect(card(page, "join_features")).toHaveCount(1);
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

test("the toolbar covers neither the zoom nor the map, whatever the window and the text size", async ({ page }) => {
  await page.goto(`/projects/${PROJECT}?env=prod&node=features&q=customer`);
  const parts = [
    page.getByRole("toolbar", { name: "Canvas" }),
    page.getByRole("search", { name: "Find on the canvas" }),
    // By its label, because a role is not found on a canvas that has no room for these buttons.
    page.getByLabel("Zoom", { exact: true }),
    page.locator(".react-flow__minimap"),
  ];
  for (const textSize of ["default", "larger"]) {
    await page.evaluate((size) => localStorage.setItem("appearance", JSON.stringify({ textSize: size })), textSize);
    await page.reload();
    await expect(card(page, "features")).toBeVisible();
    // The inspector takes some of each width.
    for (const width of [1024, 1280, 1360, 1440, 1700]) {
      await page.setViewportSize({ width, height: 900 });
      const boxes = (await Promise.all(parts.map((part) => part.boundingBox()))).filter((box) => box !== null);
      const covered = boxes.flatMap((a, index) =>
        boxes
          .slice(index + 1)
          .filter((b) => a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height),
      );
      expect(covered, `${width} pixels, ${textSize} text`).toEqual([]);
    }
  }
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
  await page.keyboard.type("python");
  await page.getByRole("option", { name: /^python/ }).click();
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

test("a note, a disabled transform and a hidden part leave the rest of the flow as it is", async ({
  page,
  request,
}) => {
  await branch(request, "views");
  await open(page, "views");

  // A note belongs to the selected node, and is saved when the focus leaves it.
  await card(page, "features").click();
  await page.keyboard.press("n");
  await page.getByLabel("Text of the note").fill("One row per customer");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Note: One row per customer" })).toBeVisible();

  // What comes after a node is hidden and brought back by the number on its card.
  await card(page, "features").click();
  await page.keyboard.press("]");
  await expect(card(page, "rate_by_plan")).toHaveCount(0);
  await expect(card(page, "customers")).toBeVisible();
  await page.getByRole("button", { name: /^Show the \d+ nodes after features$/ }).click();
  await expect(card(page, "rate_by_plan")).toBeVisible();

  // A dataset stands for the transform that writes it. The plan of a build leaves the transform out.
  await card(page, "churn_by_plan").click();
  await page.keyboard.press("d");
  const step = card(page, "rate_by_plan").locator("[data-role=transform]");
  await expect(step).toHaveAttribute("aria-label", /Disabled/);
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await card(page, "rate_by_plan").click();
  await page.keyboard.press("Shift+B");
  const row = page.getByRole("dialog").getByRole("row", { name: /^rate_by_plan/ });
  await expect(row).toContainText("Keep");
  await expect(row).toContainText("disabled");
});

test("copied cells become a typed table, and a new name for its column goes along", async ({ page, request }) => {
  await branch(request, "typed");
  await open(page, "typed");
  await page.evaluate(() => {
    const data = new DataTransfer();
    data.setData("text/plain", "plan\tprice\nbasic\t10\npro\t25.5");
    document.body.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  });
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name", { exact: true }).fill("prices");
  await expect(dialog.getByRole("button", { name: "price, row 2: 25.5" })).toBeVisible();
  await dialog.getByRole("button", { name: "Add the table" }).click();
  await expect(card(page, "prices")).toBeVisible();
  // Letters are no shortcuts as long as a dialog is there.
  await expect(dialog).toHaveCount(0);

  // The transform after it selects every column, so the new name reaches what it writes.
  await card(page, "prices").click();
  await page.keyboard.press("a");
  await page.getByRole("option", { name: /^sql/ }).click();
  await expect(edge(page, "prices", "query_prices")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();

  await card(page, "prices").click();
  await page.getByRole("tab", { name: "Schema" }).click();
  await page.getByRole("button", { name: "price", exact: true }).click();
  await dialog.getByLabel("New name").fill("monthly_price");
  await dialog.getByRole("button", { name: /^Replace \d+ place/ }).click();
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  await card(page, "prices_queried").click();
  await expect(page.getByRole("cell", { name: "monthly_price" })).toBeVisible();
});
