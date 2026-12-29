import { expect, test as setup } from "@playwright/test";

import { post, send as put } from "../e2e/project";
import { BRANCH, PROJECT, UNBUILT } from "./fixtures";

const P = `/projects/${PROJECT}`;

/** Signs in and brings the projects into the state that every picture is taken from. No picture changes it. */
setup("stage the projects", async ({ page }) => {
  setup.setTimeout(900_000);
  await page.goto("/sign-in");
  await page.getByLabel("E-mail").fill(process.env.DATENSTRECKE_ADMIN_EMAIL ?? "");
  await page.getByLabel("Password").fill(process.env.DATENSTRECKE_ADMIN_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  // From top to bottom, the flow fits the window better.
  await page.evaluate(() => localStorage.setItem("flow-direction-down", "true"));
  await page.context().storageState({ path: "tests/screenshots/.state.json" });

  const get = async (path: string, params = {}) => (await page.request.get(`/api/v1${path}`, { params })).json();
  const send = async (path: string, data: unknown, query = {}) => {
    const { status, body } = await post(page.request, path, data, query);
    expect(status, `${path}: ${JSON.stringify(body)}`).toBeLessThan(300);
    return body;
  };
  const edit = async (branch: string, path: string, message: string, before: string, after: string) => {
    const { content, hash } = await get(`${P}/files/${path}`, { ref: branch });
    expect(content).toContain(before);
    const files = [{ path, content: content.replace(before, after), base_hash: hash }];
    await send(`${P}/commits`, { branch, message, files });
  };
  const build = async () => {
    const { id } = await send(`${P}/runs`, {}, { env: BRANCH });
    const status = async () => (await get(`${P}/runs/${id}`, { env: BRANCH })).status;
    await expect.poll(status, { timeout: 600_000 }).not.toMatch(/queued|running/);
    expect(await status()).toBe("succeeded");
  };

  // The unbuilt copy is created last, so the rest is there when it is.
  const { projects } = await get("/projects");
  if (projects.some((project: { slug: string }) => project.slug === UNBUILT)) return;

  // New scores wait for a person in prod.
  await send("/projects", {
    slug: PROJECT,
    template: "churn",
    description: "Weekly churn scores for the retention team.",
  });
  await send(`${P}/branches`, { name: "approval-gate", start: "main" });
  await edit(
    "approval-gate",
    "flows/model.yaml",
    "Ask for an approval before new scores reach prod",
    "    path: ml/churn_scores.parquet\n",
    "    path: ml/churn_scores.parquet\n    checks:\n      - approval: prod\n",
  );
  await send(`${P}/merges`, { branch: "approval-gate" });
  const channel = { kind: "webhook", url: "https://hooks.example.com/ml-alerts" };
  expect((await put(page.request, "PUT", `${P}/channels/ml-alerts`, channel)).status).toBe(200);

  // The branch has two runs, and one commit to publish.
  await send(`${P}/branches`, { name: BRANCH, start: "main" });
  await build();
  await edit(
    BRANCH,
    "flows/features.yaml",
    "List the largest plans first",
    "ORDER BY churn_rate DESC",
    "ORDER BY customers DESC",
  );
  await build();

  // prod builds until the scores wait for their approval.
  await send(`${P}/runs`, {}, { env: "prod" });
  await expect
    .poll(async () => (await get("/inbox")).items.map((item: { kind: string }) => item.kind), { timeout: 600_000 })
    .toEqual(["approval"]);

  await send("/projects", {
    slug: UNBUILT,
    template: "churn",
    description: "A copy of the example to try things out.",
  });
  await send(`/projects/${UNBUILT}/branches`, { name: BRANCH, start: "main" });
});
