import { expect, test as setup } from "@playwright/test";

import { build, edit, get, post } from "../e2e/api";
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
  await page.context().storageState({ path: "screenshots/.state.json" });

  const { request } = page;
  const change = (branch: string, path: string, message: string, before: string, after: string) =>
    edit(request, { project: PROJECT, branch, path, message, before, after });
  const buildBranch = async () => expect((await build(request, PROJECT, BRANCH)).status).toBe("succeeded");

  // The unbuilt copy is created last, so the rest is there when it is.
  const { projects } = await get(request, "/projects");
  if (projects.some((project: { slug: string }) => project.slug === UNBUILT)) return;

  // New scores wait for a person in prod.
  await post(request, "/projects/create", {
    slug: PROJECT,
    template: "churn",
    description: "Weekly churn scores for the retention team.",
  });
  await post(request, `${P}/branches/create`, { name: "approval-gate", start: "main" });
  await change(
    "approval-gate",
    "flows/model.yaml",
    "Ask for an approval before new scores reach prod",
    "    path: ml/churn_scores.parquet\n",
    "    path: ml/churn_scores.parquet\n    checks:\n      - approval: prod\n",
  );
  await post(request, `${P}/merges`, { branch: "approval-gate" });
  await post(request, `${P}/channels/ml-alerts`, { kind: "webhook", url: "https://hooks.example.com/ml-alerts" });

  // The branch has two runs, and one commit to publish.
  await post(request, `${P}/branches/create`, { name: BRANCH, start: "main" });
  await buildBranch();
  await change(
    BRANCH,
    "flows/features.yaml",
    "List the largest plans first",
    "ORDER BY churn_rate DESC",
    "ORDER BY customers DESC",
  );
  await buildBranch();

  // prod builds until the scores wait for their approval.
  await post(request, `${P}/build`, {}, { env: "prod" });
  await expect
    .poll(async () => (await get(request, "/inbox")).items.map((item: { kind: string }) => item.kind), {
      timeout: 600_000,
    })
    .toEqual(["approval"]);

  await post(request, "/projects/create", {
    slug: UNBUILT,
    template: "churn",
    description: "A copy of the example to try things out.",
  });
  await post(request, `/projects/${UNBUILT}/branches/create`, { name: BRANCH, start: "main" });
});
