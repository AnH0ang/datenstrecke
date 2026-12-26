import { expect, type Page, test } from "@playwright/test";

import { post } from "../e2e/project";
import { BRANCH, PROJECT, settled, shot } from "./shot";

const P = `/projects/${PROJECT}`;
const DEV = `?env=${BRANCH}`;
const PROD = "?env=prod";

// Each step builds on the one before: the project is created, built, changed and published.
test.describe.configure({ mode: "serial" });

const inspector = (page: Page) => page.getByRole("complementary", { name: "Inspector" });
const card = (page: Page, node: string) => page.locator(`.react-flow__node[data-id="${node}"]`);

async function canvas(page: Page, env = DEV) {
  await page.goto(`${P}${env}`);
  await expect(card(page, "features")).toBeVisible();
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible({ timeout: 240_000 });
  // Top to bottom fits the window better than left to right. The Studio remembers the choice.
  const down = page.getByRole("button", { name: "Lay out top to bottom" });
  if (await down.isVisible()) await down.click();
  await page.getByRole("button", { name: "Fit the graph" }).click();
}

test("create the example project", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New project" }).first().click();
  await page.getByLabel("Key").fill(PROJECT);
  await page.getByLabel("Description").fill("Weekly churn scores for the retention team.");
  await shot(page, "new-project");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(new RegExp(`${P}\\?env=${BRANCH}`), { timeout: 240_000 });
  // The first check of a new lockfile may install its Python environment.
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible({ timeout: 240_000 });
});

test("plan and build", async ({ page }) => {
  await canvas(page);
  await page.getByRole("button", { name: "Build", exact: true }).click();
  const start = page.getByRole("dialog").getByRole("button", { name: /^Build \d+ nodes?$/ });
  await expect(start).toBeEnabled();
  await shot(page, "build-plan");
  await start.click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const run = await settled(page.request, BRANCH);
  expect(run.status).toBe("succeeded");

  await page.goto(`${P}/runs/${run.id}${DEV}`);
  await page.getByRole("button", { name: /^churn_model built/ }).click();
  await shot(page, "run-detail");
});

test("the canvas and the inspector", async ({ page }) => {
  await canvas(page);
  await card(page, "features").click();
  await expect(inspector(page).getByRole("tab", { name: "Form" })).toBeVisible();
  await shot(page, "flow-canvas");

  await inspector(page)
    .getByRole("tab", { name: /Checks/ })
    .click();
  await expect(inspector(page).getByRole("button", { name: "Add check" })).toBeVisible();
  await shot(page, "node-checks");

  await page.getByRole("button", { name: "Add node" }).click();
  await shot(page, "add-node");
});

test("the query builder", async ({ page }) => {
  await page.goto(`${P}/edit/features${DEV}&step=1`);
  await expect(page.getByRole("region", { name: "Rows" }).getByRole("row").nth(5)).toBeVisible({ timeout: 60_000 });
  await shot(page, "query-builder");
});

test("datasets", async ({ page }) => {
  await page.goto(`${P}/datasets${DEV}`);
  await expect(page.getByRole("link", { name: "features_binned" })).toBeVisible();
  // The state of each dataset comes from the plan, which arrives after the list.
  await expect(page.getByRole("table").getByText("Current").first()).toBeVisible({ timeout: 60_000 });
  await shot(page, "datasets");

  await page.goto(`${P}/datasets/features${DEV}`);
  await expect(page.getByText("Current snapshot")).toBeVisible();
  await shot(page, "dataset-overview");

  await page.getByRole("tab", { name: "Data" }).click();
  await expect(page.getByRole("region", { name: "Rows" }).getByRole("row").nth(5)).toBeVisible({ timeout: 60_000 });
  await shot(page, "dataset-data");
});

test("models", async ({ page }) => {
  await page.goto(`${P}/models/churn_model${DEV}`);
  await expect(page.getByText("What it was trained from")).toBeVisible();
  await shot(page, "model-versions");

  await page.getByRole("tab", { name: "Evaluation" }).click();
  await expect(page.getByText("ROC curve")).toBeVisible();
  await shot(page, "model-evaluation");
});

test("checks", async ({ page }) => {
  await page.goto(`${P}/checks${DEV}`);
  await expect(page.getByRole("link", { name: "evaluation" })).toBeVisible();
  await shot(page, "checks");
});

test("files", async ({ page }) => {
  await page.goto(`${P}/files${DEV}`);
  await page.getByRole("navigation", { name: "Files" }).getByRole("button", { name: "features.yaml" }).first().click();
  await expect(page.locator(".monaco-editor").getByText("customers").first()).toBeVisible();
  await shot(page, "files");
});

test("save an edit", async ({ page }) => {
  await canvas(page);
  await card(page, "churn_by_plan").click();
  // The form takes an edit when the field loses the focus.
  await inspector(page).getByLabel("Description").click();
  await page.keyboard.type("Churn rate per plan, for the weekly report.");
  await page.keyboard.press("Tab");
  const save = page
    .locator("main button")
    .filter({ hasText: /^\s*Save$/ })
    .first();
  await expect(save).toBeEnabled();
  await save.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Message").fill("Describe churn_by_plan");
  await shot(page, "save-dialog");
  await dialog.getByRole("button", { name: "Save", exact: true }).click();
  await expect(dialog).toHaveCount(0);
});

test("review and publish", async ({ page }) => {
  await page.goto(`${P}/changes${DEV}`);
  await expect(page.getByText("What changes")).toBeVisible();
  await expect(page.getByRole("button", { name: "Publish to prod" })).toBeEnabled({ timeout: 240_000 });
  await expect(page.getByText("Checking…")).toHaveCount(0);
  await shot(page, "changes");

  await page.getByRole("button", { name: "Publish to prod" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  const run = await settled(page.request, "prod");
  expect(run.status).toBe("succeeded");
});

test("triggers", async ({ page }) => {
  await page.goto(`${P}/triggers${PROD}`);
  await expect(page.getByRole("switch", { name: "weekly_scores is active" })).toBeVisible();
  await shot(page, "triggers");
});

test("an approval in the inbox", async ({ page }) => {
  // A gate on the scores: prod keeps the old snapshot until a person approves the new one.
  const branch = "approval-gate";
  const path = "flows/model.yaml";
  const created = await post(page.request, `/projects/${PROJECT}/branches/create`, { name: branch, start: "main" });
  expect(created.status, JSON.stringify(created.body)).toBeLessThan(300);
  const file = await (
    await page.request.get(`/api/v1/projects/${PROJECT}/files/${path}`, { params: { ref: branch } })
  ).json();
  const gated = (file.content as string).replace(
    /(\n  scores:\n(?: {4}.*\n)+)/,
    (block: string) => `${block}    checks:\n      - approval: prod\n`,
  );
  expect(gated).toContain("approval: prod");
  const committed = await post(page.request, `/projects/${PROJECT}/commits`, {
    branch,
    message: "Ask for an approval before new scores reach prod",
    files: [{ path, content: gated, base_hash: file.hash }],
  });
  expect(committed.status, JSON.stringify(committed.body)).toBeLessThan(300);
  const published = await post(page.request, `/projects/${PROJECT}/merges`, { branch, build: true });
  expect(published.status, JSON.stringify(published.body)).toBeLessThan(300);
  const run = await settled(page.request, "prod", true);

  await page.goto("/inbox");
  await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  await shot(page, "inbox");

  await page.goto(`${P}/runs/${run.id}${PROD}`);
  await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  await shot(page, "run-approval");
  await page.getByRole("button", { name: "Approve" }).click();
  expect((await settled(page.request, "prod")).status).toBe("succeeded");

  await page.goto(`${P}/runs${PROD}`);
  await expect(page.getByRole("table").getByRole("row").nth(2)).toBeVisible();
  await shot(page, "runs");
});

test("project settings", async ({ page }) => {
  await page.goto(`${P}/settings/connections${DEV}`);
  await expect(page.getByRole("button", { name: "Actions for lake" })).toBeVisible();
  await shot(page, "connections");
  await page.getByRole("button", { name: "Add connection" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name").fill("raw_events");
  await dialog.getByLabel("Description").fill("Event exports of the web shop");
  await dialog.getByLabel("Bucket").fill("acme-lake/raw");
  await dialog.getByLabel("Region").fill("eu-central-1");
  await shot(page, "connection-add");
  await dialog.getByRole("button", { name: "Cancel" }).click();

  await page.goto(`${P}/settings/parameters${DEV}`);
  await expect(page.getByRole("button", { name: "Add parameter" })).toBeVisible();
  await shot(page, "parameters");

  await page.goto(`${P}/settings/notifications${DEV}`);
  await page.getByRole("button", { name: "Add channel" }).first().click();
  await dialog.getByLabel("Name").fill("ml-alerts");
  await dialog.getByRole("radio", { name: "Webhook" }).click();
  await dialog.getByLabel("Webhook address").fill("https://hooks.example.com/ml-alerts");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Test" })).toBeVisible();
  await shot(page, "notifications");

  await page.goto(`${P}/settings/members${DEV}`);
  await expect(page.getByRole("button", { name: "Add member" })).toBeVisible();
  await shot(page, "members");
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(dialog.getByRole("radio", { name: "Person" })).toBeVisible();
  await shot(page, "member-add");
  await dialog.getByRole("button", { name: "Cancel" }).click();

  await page.goto(`${P}/settings/branches${DEV}`);
  await expect(page.getByRole("button", { name: "Create branch" })).toBeVisible();
  await shot(page, "branches");

  await page.goto(`${P}/settings/audit${DEV}`);
  await expect(page.getByRole("table").getByRole("row").nth(3)).toBeVisible();
  await shot(page, "audit-log");
});

test("a personal token", async ({ page }) => {
  await page.goto("/account");
  await page.getByRole("button", { name: "New token" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("combobox").first().click();
  await page.getByRole("option", { name: PROJECT }).click();
  await dialog.getByLabel("Name").fill("laptop");
  // The picture is taken before the token exists, so that it shows no secret.
  await shot(page, "token-new");
});

test("roles and pools", async ({ page }) => {
  await page.goto("/roles");
  await expect(page.getByText("instance-admin")).toBeVisible();
  await shot(page, "roles");

  await page.goto("/pools");
  await expect(page.getByText("interactive")).toBeVisible();
  await shot(page, "pools");
});

test("a notebook", async ({ page }) => {
  await page.goto(`${P}/notebooks${DEV}`);
  await page.getByRole("button", { name: "Open" }).click();
  const notebook = page.frameLocator("iframe");
  await expect(notebook.getByText("Who churns?")).toBeVisible({ timeout: 240_000 });
  await shot(page, "notebook");
  await page.getByRole("button", { name: "Stop session" }).click();
});

test("the command bar and the list of projects", async ({ page }) => {
  await canvas(page);
  await card(page, "features").click();
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("dialog", { name: "Command bar" })).toBeVisible();
  await shot(page, "command-bar");

  await page.goto("/");
  await expect(page.getByRole("link", { name: PROJECT })).toBeVisible();
  await shot(page, "projects");
});
