import { expect, type Page, test } from "@playwright/test";

import { branch, post, PROJECT } from "./project";

const dataset = (name: string, env: string, tab = "overview") =>
  `/projects/${PROJECT}/datasets/${name}?env=${env}&tab=${tab}`;

/** The text of the editor on the page of queries. */
async function write(page: Page, text: string) {
  await page.locator(".monaco-editor").first().click();
  // The browser of the tests says that it runs on Windows, so the editor takes the keys of Windows.
  await page.keyboard.press("Control+a");
  await page.keyboard.insertText(text);
}

test("profile a file, filter its rows, and draw them", async ({ page, request }) => {
  await branch(request, "explore");

  // A file that is read in place has no snapshot. Its statistics are computed on request.
  await page.goto(dataset("customers", "explore"));
  await page.getByRole("button", { name: "Compute statistics" }).click();
  await page.getByRole("button", { name: "plan", exact: true }).click();
  const profile = page.getByRole("dialog");
  await expect(profile.getByText("Most frequent values")).toBeVisible();

  // A frequent value leads to its rows, and another filter narrows them down.
  await profile.getByRole("button", { name: /^pro/ }).click();
  await expect(page.getByText(/^Rows 1 to .* that fit the filter$/)).toBeVisible();
  await expect(page.getByLabel("Value")).toHaveValue("pro");
  await page.getByRole("button", { name: "Add a filter" }).click();
  await page.getByLabel("Value").last().fill("7");
  await page.keyboard.press("Enter");
  await expect(page.getByText(/that fit the filters$/)).toBeVisible();

  // The filters stay for the charts, and the chart is a part of the address.
  await page.getByRole("tab", { name: "Charts" }).click();
  await page.getByRole("button", { name: "Remove the filter" }).last().click();
  await page.getByRole("radio", { name: "Bars" }).click();
  await page.getByLabel("Axis", { exact: true }).click();
  await page.getByRole("option", { name: /^country/ }).click();
  await expect(page.getByText("Number of rows for each country")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Number of rows for each country")).toBeVisible();
});

test("page through the rows and sort all of them", async ({ page, request }) => {
  await branch(request, "pages");
  await page.goto(dataset("customers", "pages", "data"));
  await expect(page.getByText(/^Rows 1 to 1,000 of/)).toBeVisible();
  await page.getByRole("button", { name: "Next rows" }).click();
  await expect(page.getByText(/^Rows 1,001 to/)).toBeVisible();
  // Another order starts on its first page. The second click turns it around.
  await page.getByRole("button", { name: /^customer_id/ }).click();
  await expect(page.getByText(/^Rows 1 to 1,000 of/)).toBeVisible();
  await page.getByRole("button", { name: /^customer_id/ }).click();
  await expect(page.locator("tbody td").first()).toHaveText("5,000");
});

test("see what goes with a target", async ({ page, request }) => {
  await branch(request, "target");
  await page.goto(dataset("customers", "target", "correlations"));
  // The training step further down says what is predicted.
  await expect(page.getByRole("combobox").filter({ hasText: "churned" })).toBeVisible();
  await page.getByRole("button", { name: "Chart of plan" }).click();
  await expect(page.getByText("Number of rows for each plan, by churned")).toBeVisible();
});

test("query all datasets, and read no file", async ({ page, request }) => {
  await branch(request, "query");
  await page.goto(dataset("customers", "query"));
  // The first link with this name is the one of the sidebar.
  await page.getByRole("link", { name: "Query", exact: true }).nth(1).click();
  await page.getByRole("button", { name: /^Run/ }).click();
  await expect(page.getByText("100 rows")).toBeVisible();

  await write(page, "SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan");
  await page.keyboard.press("ControlOrMeta+Enter");
  await expect(page.getByText("3 rows")).toBeVisible();
  await page.getByRole("radio", { name: "Chart" }).click();
  await expect(page.getByText("Sum of customers for each plan")).toBeVisible();

  await write(page, "SELECT * FROM read_csv('/etc/passwd')");
  await page.keyboard.press("ControlOrMeta+Enter");
  await expect(page.getByText("A query reads datasets by their names, and no files")).toBeVisible();
});

test("download a snapshot in every format", async ({ page, request }) => {
  await branch(request, "downloads");
  const { body } = await post(request, `/projects/${PROJECT}/build`, { targets: ["features"] }, { env: "downloads" });
  const run = async () =>
    (await (await request.get(`/api/v1/projects/${PROJECT}/runs/${body.id}?env=downloads`)).json()).status;
  await expect.poll(run, { timeout: 60_000 }).toBe("succeeded");
  await page.goto(dataset("features", "downloads"));
  for (const [title, file] of [
    ["Parquet", "features.parquet"],
    ["CSV", "features.csv"],
    ["Excel", "features.xlsx"],
  ] as const) {
    await page.getByRole("button", { name: "Export", exact: true }).click();
    const download = page.waitForEvent("download");
    await page.getByRole("menuitem", { name: title }).click();
    expect((await download).suggestedFilename()).toBe(file);
  }
});

test("put a chart and a query on a report, and arrange it", async ({ page, request }) => {
  await branch(request, "report");
  await page.goto(dataset("customers", "report", "charts"));
  await page.getByRole("radio", { name: "Key figure" }).click();
  await page.getByRole("button", { name: "Add to report" }).click();
  await page.getByLabel("Title of the report").fill("Customers at a glance");
  await page.getByLabel("Title of the chart").fill("All customers");
  await page.getByRole("dialog").getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("Added to Customers at a glance")).toBeVisible();

  const query = "SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan ORDER BY plan";
  await page.goto(`/projects/${PROJECT}/query?env=report&query=${encodeURIComponent(query)}`);
  await expect(page.getByText("3 rows")).toBeVisible();
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page
      .getByRole("button", { name: "Download" })
      .click()
      .then(() => page.getByRole("menuitem", { name: "CSV" }).click()),
  ]);
  expect(file.suggestedFilename()).toBe("result.csv");
  await page.getByRole("button", { name: "Add to report" }).click();
  await page.getByLabel("Title of the table").fill("By plan");
  await page.getByRole("dialog").getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByText("5,000")).toBeVisible();
  await expect(page.getByRole("cell", { name: "pro" })).toBeVisible();

  // With the keyboard, the second item becomes the first one.
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Move By plan", exact: true }).focus();
  await page.keyboard.press("Space");
  await expect(page.getByText("Picked up from place 2 of 2")).toBeAttached();
  // The list measures its items now. Nobody is as fast as a test.
  await page.waitForTimeout(200);
  await page.keyboard.press("ArrowUp");
  await expect(page.getByText("Moved to place 1 of 2")).toBeAttached();
  await page.keyboard.press("Space");
  await page.getByLabel("Width of item 1").click();
  await page.getByRole("option", { name: "Whole row" }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved to report")).toBeVisible();
  await page.reload();
  await expect(page.locator("main").getByRole("heading", { level: 2 })).toHaveText(["By plan", "All customers"]);
});
