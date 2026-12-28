import { type APIRequestContext, expect, test } from "@playwright/test";

import { branch, build, post, PROJECT } from "./project";

const FLOW = "flows/features.yaml";

/** Changes the flow of the features on a branch, as somebody does who edits its text. */
async function edit(request: APIRequestContext, name: string, from: string, to: string) {
  const answer = await request.get(`/api/v1/projects/${PROJECT}/flow-files`, { params: { ref: name } });
  const { files } = (await answer.json()) as { files: { path: string; content: string; hash: string }[] };
  const file = files.find((item) => item.path === FLOW)!;
  expect(file.content).toContain(from);
  const changed = { path: FLOW, content: file.content.replace(from, to), base_hash: file.hash };
  const { status, body } = await post(request, `/projects/${PROJECT}/commits`, { branch: name, files: [changed] });
  expect(status, JSON.stringify(body)).toBeLessThan(300);
}

test("compare two snapshots, open the older one, and follow a column", async ({ page, request }) => {
  test.setTimeout(300_000);
  await branch(request, "compare-data");
  await build(request, "compare-data", ["features"]);
  // Without a purchase, somebody counts as if they had one.
  await edit(request, "compare-data", "n_purchases: COALESCE(n_purchases, 0)", "n_purchases: GREATEST(n_purchases, 1)");
  await build(request, "compare-data", ["features"]);

  await page.goto(`/projects/${PROJECT}/datasets/features?env=compare-data&tab=history`);
  await page.getByRole("button", { name: "Compare", exact: true }).last().click();
  const sheet = page.getByRole("dialog");
  // The check of the dataset says what names a row.
  await expect(sheet.getByRole("button", { name: "Columns that name a row" })).toHaveText("customer_id");
  await expect(sheet.getByRole("button", { name: /^Added 0/ })).toBeDisabled();
  await sheet.getByRole("button", { name: "n_purchases", exact: true }).click();
  await expect(sheet.getByRole("cell", { name: "0 now 1" }).first()).toBeVisible();
  await page.keyboard.press("Escape");

  // The older one has its own rows, and the address leads to it.
  await page.getByRole("button", { name: "Open", exact: true }).last().click();
  await expect(page.getByText("You see the snapshot of")).toBeVisible();
  await page.getByRole("tab", { name: "Data" }).click();
  await expect(page.getByText(/^Rows 1 to 1,000 of 5,000$/)).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Show the current one" }).click();
  await expect(page.getByText("You see the snapshot of")).toBeHidden();

  // From the profile of a column to where it comes from.
  await page.getByRole("tab", { name: "Overview" }).click();
  await page.getByRole("button", { name: "spend", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Lineage" }).click();
  await page.getByRole("link", { name: "events.amount" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "events" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Column to follow" })).toHaveText("amount");
  await expect(page.getByRole("link", { name: "features.spend" })).toBeVisible();
});
