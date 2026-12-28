import { expect, type Page, test } from "@playwright/test";

import { branch, PROJECT } from "./project";

/** The steps of the query builder in their order, by their titles. */
const titles = (page: Page) => page.locator("[data-step] span.font-bold");
const step = (page: Page, title: string) => page.locator("[data-step]", { hasText: title });
const rows = (page: Page) => page.getByRole("grid", { name: "Rows" });

/** Moves the row of a list one place down, as somebody without a mouse does. */
async function moveDown(page: Page, grip: string, place: string) {
  await page.getByRole("button", { name: grip }).focus();
  await page.keyboard.press("Space");
  await expect(page.getByText(/^Picked up from/)).toBeAttached();
  // The list measures its rows now. Nobody is as fast as a test.
  await page.waitForTimeout(200);
  await page.keyboard.press("ArrowDown");
  await expect(page.getByText(`Moved to ${place}`)).toBeAttached();
  await page.keyboard.press("Space");
}

async function open(page: Page, env: string, transform = "join_features") {
  await page.goto(`/projects/${PROJECT}/edit/${transform}?env=${env}`);
  await expect(page.getByText(/^Sample ·/)).toBeVisible();
}

test("a step is disabled, commented, coloured and grouped", async ({ page, request }) => {
  await branch(request, "step-fields");
  await open(page, "step-fields");
  await expect(rows(page).getByRole("columnheader", { name: /^email/ })).toHaveCount(0);

  // Without the step that drops it, the column is back.
  await page.getByRole("switch", { name: "Use this step" }).click();
  await expect(rows(page).getByRole("columnheader", { name: /^email/ })).toBeVisible();
  await expect(step(page, "Drop columns")).toContainText("disabled");
  await page.getByRole("textbox", { name: "Comment" }).fill("Nobody may see an address.");
  await page.getByRole("textbox", { name: "Comment" }).blur();
  await expect(step(page, "Drop columns")).toContainText("Nobody may see an address.");

  // Two steps are picked, get a colour and a group, and the group folds.
  await page.getByRole("checkbox", { name: "Pick step 2" }).click();
  await step(page, "Drop columns").click({ modifiers: ["Shift"] });
  await expect(page.getByText("2 steps picked")).toBeVisible();
  await page.getByRole("button", { name: "More for the picked steps" }).click();
  await page.getByRole("menuitem", { name: "Colour green" }).click();
  await page.getByRole("button", { name: "More for the picked steps" }).click();
  await page.getByRole("menuitem", { name: "Group…" }).click();
  await page.getByLabel("Name").fill("tidy up");
  await page.getByRole("dialog").getByRole("button", { name: "Group" }).click();
  await expect(page.getByRole("region", { name: "Group tidy up" }).locator("[data-step]")).toHaveCount(2);
  await page.getByRole("button", { name: "Collapse tidy up" }).click();
  await expect(titles(page)).toHaveText(["Join"]);

  await page.getByRole("tab", { name: "YAML" }).click();
  await page.locator(".monaco-editor").hover();
  await expect(async () => {
    await page.mouse.wheel(0, 60);
    for (const line of ["enabled: false", "comment: Nobody may see an address.", "color: green", "group: tidy up"])
      await expect(page.getByText(line).last()).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 15_000 });
});

test("steps are dragged, moved with the keyboard, duplicated, and taken back", async ({ page, request }) => {
  await branch(request, "step-order");
  await open(page, "step-order");
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Drop columns"]);

  const from = await step(page, "Drop columns").boundingBox();
  const to = await step(page, "Add columns").boundingBox();
  if (!from || !to) throw new Error("The steps are not on the screen");
  await page.mouse.move(from.x + 40, from.y + 20);
  await page.mouse.down();
  await page.mouse.move(from.x + 40, from.y, { steps: 5 });
  await page.mouse.move(to.x + 40, to.y + 10, { steps: 10 });
  await page.mouse.up();
  await expect(titles(page)).toHaveText(["Join", "Drop columns", "Add columns"]);
  await expect(page).toHaveURL(/step=1/);

  await moveDown(page, "Move step 2", "place 3 of 3");
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Drop columns"]);

  await step(page, "Add columns").click();
  await page.keyboard.press("ControlOrMeta+d");
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Add columns", "Drop columns"]);
  await page.keyboard.press("Delete");
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Drop columns"]);
  await page.keyboard.press("ControlOrMeta+z");
  await expect(titles(page)).toHaveCount(4);
});

test("steps are copied to another transform, with the dataset that they join", async ({ page, request, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await branch(request, "step-copy");
  await open(page, "step-copy");
  await step(page, "Join").click({ button: "right" });
  // Letting go of the button chooses nothing yet.
  await expect(page.getByRole("menuitem", { name: "Copy" })).toBeVisible();
  await expect(page.getByText(/1 step copied/)).toHaveCount(0);
  await page.getByRole("menuitem", { name: "Copy" }).click();
  await expect(page.getByText(/1 step copied/)).toBeVisible();

  await open(page, "step-copy", "summarize_activity");
  await expect(titles(page)).toHaveText(["Filter rows", "Group and aggregate"]);
  // A transform cannot read what is made from its own result, so the check says that. The step and its input are there.
  await page.getByRole("button", { name: "Paste" }).click();
  await expect(titles(page)).toHaveText(["Filter rows", "Group and aggregate", "Join"]);
  await expect(page.getByRole("combobox", { name: "Join with" })).toHaveText("activity");
});

test("a value and a suggestion each start a step", async ({ page, request }) => {
  await branch(request, "step-start");
  await open(page, "step-start");
  await rows(page).getByRole("gridcell", { name: "basic", exact: true }).first().click();
  await page.getByRole("menuitem", { name: /^Keep rows with this value/ }).click();
  await expect(step(page, "Filter rows")).toContainText("plan = 'basic'");
  await expect(page.getByRole("combobox", { name: "Value" })).toHaveText("basic");
  await expect(rows(page).getByRole("gridcell", { name: "pro", exact: true })).toHaveCount(0);

  // The summary of the new rows finds that the column has one value left, and offers to drop it.
  await page.getByRole("button", { name: /^Steps for plan, \d suggested/ }).click();
  await page.getByRole("menuitem", { name: /^Drop the column Every row has the same value/ }).click();
  await expect(rows(page).getByRole("columnheader", { name: /^plan/ })).toHaveCount(0);
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Drop columns", "Filter rows", "Drop columns"]);
});

test("the rows are looked at in another way without a change of the steps", async ({ page, request }) => {
  await branch(request, "step-view");
  await open(page, "step-view");
  const heads = rows(page).getByRole("columnheader");
  await expect(heads.first()).toContainText("unique");
  await page.getByRole("button", { name: /^Columns/ }).click();
  await page.getByRole("checkbox", { name: /^customer_id/ }).click();
  await moveDown(page, "Move plan", "place 3 of 9");
  await page.keyboard.press("Escape");
  await expect(heads.nth(0)).toContainText("country");
  await expect(heads.nth(1)).toContainText("plan");
  await page.getByRole("textbox", { name: "Find in these rows" }).fill("basic");
  await expect(page.getByText(/^\d+ of these 1,000 rows hold “basic”/)).toBeVisible();
  await expect(rows(page).getByRole("gridcell", { name: "pro", exact: true })).toHaveCount(0);

  // Only customers of one plan are read. The sample stays with the transform in this browser.
  await page.getByRole("textbox", { name: "Find in these rows" }).fill("");
  await page.getByRole("button", { name: "Sample: first rows" }).click();
  await page.getByRole("radio", { name: /^Rows that fit/ }).click();
  await page.getByRole("textbox", { name: "Condition" }).fill("plan = 'pro'");
  await page.getByRole("button", { name: "Use this sample" }).click();
  await expect(page.getByText(/rows where plan = 'pro'$/)).toBeVisible();
  await expect(rows(page).getByRole("gridcell", { name: "basic", exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText(/rows where plan = 'pro'$/)).toBeVisible();
  await expect(titles(page)).toHaveText(["Join", "Add columns", "Drop columns"]);
});

test("every step has a form", async ({ page, request }) => {
  await branch(request, "step-forms");
  await open(page, "step-forms");
  const add = page.getByRole("button", { name: "Add a step" });
  const options = page.getByRole("dialog").getByRole("option");
  await add.click();
  await expect(options.first()).toBeVisible();
  const count = await options.count();
  expect(count).toBeGreaterThan(40);
  await page.keyboard.press("Escape");
  for (let index = 0; index < count; index += 1) {
    await add.click();
    const name = (await options.nth(index).innerText()).split("\n")[0] ?? "";
    await options.nth(index).click();
    await expect(page.getByRole("heading", { level: 1, name, exact: true })).toBeVisible();
    // Beside the comment and the switch, there is something to fill in. No step is left to the YAML.
    const controls = page.locator("#form").locator("input, textarea, button");
    const own = controls.and(page.locator(':not([aria-label="Comment"], [aria-label="Use this step"])'));
    await expect(own.first(), `${name} has no form`).toBeVisible();
    await expect(page.getByText(/^Edit the step .* as YAML/), `${name} has no form`).toHaveCount(0);
    // Keys go to the menu as long as it is there.
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.keyboard.press("ControlOrMeta+z");
    await expect(titles(page)).toHaveCount(3);
  }
});

test("a condition has groups, and dates that count back from the run", async ({ page, request }) => {
  await branch(request, "step-groups");
  await open(page, "step-groups", "summarize_activity");
  await step(page, "Filter rows").click();
  await page.getByRole("button", { name: "Write an expression instead" }).click();
  const text = page.getByRole("textbox", { name: "Condition" });
  await text.fill("kind = 'purchase'");
  await page.getByRole("button", { name: "Edit it in rows instead" }).click();

  // A group starts with the other word than the rows around it.
  await page.getByRole("button", { name: "Add a group" }).click();
  const choose = async (row: string, control: string, option: RegExp) => {
    await page
      .getByRole("group", { name: `Condition ${row}`, exact: true })
      .getByRole("combobox", { name: control })
      .click();
    await page.getByRole("option", { name: option }).click();
  };
  await choose("2.1", "Column", /^ts /);
  await choose("2.1", "Operator", /^is in the last/);
  await choose("2.2", "Column", /^amount /);
  await choose("2.2", "Operator", /^is empty/);
  await expect(page.getByText("The time counts back from the date of the run")).toBeVisible();
  await page.getByRole("button", { name: "Write an expression instead" }).click();
  await expect(text).toHaveValue(
    "kind = 'purchase' AND (CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months' " +
      "AND CAST(ts AS DATE) <= ${run.date} OR amount IS NULL)",
  );
  await expect(page.getByText(/^Sample ·/)).toBeVisible();
});

test("the help of an expression writes a function at the cursor", async ({ page, request }) => {
  await branch(request, "step-help");
  await open(page, "step-help");
  await page.getByRole("button", { name: "Add a step" }).click();
  await page.getByRole("option", { name: /^Filter rows/ }).click();
  await page.getByRole("button", { name: "Write an expression instead" }).click();
  await page.getByRole("button", { name: "Functions with examples" }).click();
  await page.getByPlaceholder("What do you want to compute?").fill("largest value of a row");
  await expect(page.getByRole("option", { name: /GREATEST\(-5, 0\) → 0/ })).toBeVisible();
  await page.keyboard.press("Enter");
  const condition = page.getByRole("textbox", { name: "Condition" });
  await expect(condition).toHaveValue("GREATEST(, 0)");
  await condition.pressSequentially("spend");
  await page.keyboard.press("Escape");
  await expect(condition).toHaveValue("GREATEST(spend, 0)");
});
