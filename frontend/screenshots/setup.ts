import { expect, test as setup } from "@playwright/test";

import { post } from "../e2e/project";
import { BIKES, BRANCH, PROJECT, UNBUILT } from "./fixtures";

const FEATURES = "flows/features.yaml";
/** A day before or after today, as the engine writes it. */
const day = (ahead: number) => new Date(Date.now() + ahead * 86_400_000).toISOString().slice(0, 10);

/** Signs in and brings the projects into the state that every picture is taken from. No picture changes it. */
setup("stage the projects", async ({ page, playwright, baseURL }) => {
  setup.setTimeout(900_000);
  await page.goto("/sign-in");
  await page.getByLabel("E-mail").fill(process.env.DATENSTRECKE_ADMIN_EMAIL ?? "");
  await page.getByLabel("Password").fill(process.env.DATENSTRECKE_ADMIN_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  // From top to bottom, the flow fits the window better.
  await page.evaluate(() => localStorage.setItem("flow-direction-down", "true"));
  await page.context().storageState({ path: "screenshots/.state.json" });

  const get = async (path: string, params = {}) => (await page.request.get(`/api/v1${path}`, { params })).json();
  const send = async (path: string, data: unknown, query = {}) => {
    const { status, body } = await post(page.request, path, data, query);
    expect(status, `${path}: ${JSON.stringify(body)}`).toBeLessThan(300);
    return body;
  };
  const create = (project: string, template: string, description: string) =>
    send("/projects/create", { slug: project, template, description });
  const branch = (project: string, name: string) =>
    send(`/projects/${project}/branches/create`, { name, start: "main" });
  const edited = async (project: string, ref: string, path: string, before: string, after: string) => {
    const { content, hash } = await get(`/projects/${project}/files/${path}`, { ref });
    expect(content).toContain(before);
    return [{ path, content: content.replace(before, after), base_hash: hash }];
  };
  const edit = async (
    project: string,
    name: string,
    path: string,
    message: string,
    [before, after]: [string, string],
  ) => {
    const files = await edited(project, name, path, before, after);
    await send(`/projects/${project}/commits`, { branch: name, message, files });
  };
  const build = async (project: string, env: string, data = {}, end = "succeeded") => {
    const { id } = await send(`/projects/${project}/build`, data, { env });
    const status = async () => (await get(`/projects/${project}/runs/${id}`, { env })).status;
    await expect.poll(status, { timeout: 600_000 }).not.toMatch(/queued|running/);
    expect(await status()).toBe(end);
  };

  // The unbuilt copy is created last, and its first branch at the very end, so the rest is there when they are.
  const { projects } = await get("/projects");
  if (projects.some((project: { slug: string }) => project.slug === UNBUILT)) {
    const { branches } = await get(`/projects/${UNBUILT}/branches`);
    if (branches.some((item: { name: string }) => item.name === BRANCH)) return;
  }

  // New scores wait for a person in prod.
  await create(PROJECT, "churn", "Weekly churn scores for the retention team.");
  await branch(PROJECT, "approval-gate");
  await edit(PROJECT, "approval-gate", "flows/model.yaml", "Ask for an approval before new scores reach prod", [
    "    path: ml/churn_scores.parquet\n",
    "    path: ml/churn_scores.parquet\n    checks:\n      - approval: prod\n",
  ]);
  await send(`/projects/${PROJECT}/merges`, { branch: "approval-gate" });
  await send(`/projects/${PROJECT}/channels/ml-alerts`, {
    kind: "webhook",
    url: "https://hooks.example.com/ml-alerts",
  });

  // The branch has two runs, and one commit to publish.
  await branch(PROJECT, BRANCH);
  await build(PROJECT, BRANCH);
  await edit(PROJECT, BRANCH, FEATURES, "List the largest plans first", [
    "ORDER BY churn_rate DESC",
    "ORDER BY customers DESC",
  ]);
  await build(PROJECT, BRANCH);

  // prod builds until the scores wait for their approval.
  await send(`/projects/${PROJECT}/build`, {}, { env: "prod" });
  const waiting = async () => (await get("/inbox")).items.map((item: { kind: string }) => item.kind);
  await expect.poll(waiting, { timeout: 600_000 }).toEqual(["approval"]);

  // The larger example forecasts once for each of the last weeks, as if somebody had built it on that day.
  await create(BIKES, "bikeshare", "Demand, repairs and tickets of a city bike share.");
  for (const ahead of [-35, -28, -21, -14, -7]) {
    await build(BIKES, "prod", {
      targets: ["demand_forecast", "forecast_quality"],
      run_date: day(ahead),
      params: { known_until: `${day(ahead)}T23:59:59` },
    });
  }
  // Everything but the work orders, which wait for a person.
  const files = ["demand_forecast", "demand_history", "busiest_stations", "odd_trips", "ticket_priorities"];
  const tables = ["forecast_quality", "demand_evaluation", "kind_figures", "bike_risks", "report_figures"];
  await build(BIKES, "prod", { targets: [...files, ...tables] });
  await branch(BIKES, BRANCH);
  await build(BIKES, BRANCH);
  // The addresses are made up, and nothing is built in prod after them.
  await send(`/projects/${BIKES}/channels/operations`, { kind: "slack", url: "https://hooks.example.com/operations" });
  await send(`/projects/${BIKES}/channels/workshop`, { kind: "email", target: "workshop@example.com" });

  // In the copy, a second person looks at a branch before it is published.
  await create(UNBUILT, "churn", "A copy of the example to try things out.");
  await branch(UNBUILT, "second-person");
  await edit(UNBUILT, "second-person", "datenstrecke.yaml", "Ask a second person before a branch is published", [
    "params:\n",
    "review:\n  publish: true\n\nparams:\n",
  ]);
  await send(`/projects/${UNBUILT}/merges`, { branch: "second-person" });

  // So the commit on this branch is of somebody else.
  await branch(UNBUILT, "spend-per-visit");
  const { id } = await send(`/projects/${UNBUILT}/service-accounts/create`, { name: "colleague" });
  const { roles } = await get(`/projects/${UNBUILT}/members`);
  const role = roles.find((item: { name: string }) => item.name === "developer").id;
  await send(`/projects/${UNBUILT}/members/create`, { kind: "service", principal: id, role });
  const scopes = ["flow:read", "flow:write"];
  const { secret } = await send(`/projects/${UNBUILT}/service-accounts/${id}/tokens`, { name: "commit", scopes });
  const colleague = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${secret}` },
  });
  const drop = "      - drop: [email, signup_date, last_seen]\n";
  const visits = "      - with_columns:\n          spend_per_visit: spend / GREATEST(n_events, 1)\n";
  const committed = await colleague.post(`/api/v1/projects/${UNBUILT}/commits`, {
    data: {
      branch: "spend-per-visit",
      message: "Add the spend of a visit",
      files: await edited(UNBUILT, "spend-per-visit", FEATURES, drop, drop + visits),
    },
  });
  expect(committed.status(), await committed.text()).toBeLessThan(300);
  await colleague.dispose();

  // Here the model of today goes on scoring in the coming weeks, and the time since the last visit drifts.
  await branch(UNBUILT, "next-weeks");
  await edit(UNBUILT, "next-weeks", "flows/model.yaml", "Warn when the customers drift away from the training data", [
    "    path: ml/churn_scores.parquet\n",
    "    path: ml/churn_scores.parquet\n    checks:\n      - drift: {against: churn_model, max_psi: 0.2, warn: 0.1}\n        severity: warn\n",
  ]);
  for (const ahead of [0, 7, 14, 21, 28]) {
    // With a window of its own, so that the first branch finds nothing that is built already.
    const params = { train_start: day(-365) };
    await build(UNBUILT, "next-weeks", { targets: ["churn_scores"], run_date: day(ahead), params });
  }

  // And here a customer has several rows, which the check of the dataset refuses.
  await branch(UNBUILT, "events-by-kind");
  await edit(UNBUILT, "events-by-kind", FEATURES, "Count the events of each kind", [
    "by: [customer_id]",
    "by: [customer_id, kind]",
  ]);
  await build(UNBUILT, "events-by-kind", { targets: ["features"] }, "failed");
  await branch(UNBUILT, BRANCH);
});
