import { expect, resize, test } from "./fixtures";

test("query builder", async ({ open, page, shot }) => {
  // The transform that writes the dataset features.
  await open("/edit/join_features");
  await page.getByRole("button", { name: "Add columns" }).click();
  await page.getByRole("gridcell", { name: "customer1@example.com" }).waitFor();
  // The summaries come after the rows.
  await shot("query-builder", page.getByText("5 distinct", { exact: true }));
});

test("condition with groups", async ({ open, page, shot }) => {
  await open("/edit/summarize_activity");
  await page.getByRole("button", { name: "Filter rows" }).click();
  await page.getByRole("button", { name: "Write an expression instead" }).click();
  const recent = "(CAST(ts AS DATE) > ${run.date} - INTERVAL '12 months' AND CAST(ts AS DATE) <= ${run.date})";
  await page
    .getByRole("textbox", { name: "Condition" })
    .fill(`${recent} AND (kind = 'click' OR (kind = 'purchase' AND amount >= 20))`);
  await page.getByRole("button", { name: "Edit it in rows instead" }).click();
  // The form needs most of the window.
  await resize(page, 1100);
  const edge = page.getByRole("separator").last();
  for (let step = 0; step < 4; step += 1) await edge.press("ArrowDown");
  await edge.blur();
  await expect(page.getByRole("gridcell", { name: "purchase" }).first()).toBeVisible();
  await expect(page.getByText("2 distinct", { exact: true })).toBeVisible();
  await shot("condition-groups", page.getByText("The time counts back from the date of the run"));
});
