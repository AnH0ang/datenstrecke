import { expect, test as setup } from "@playwright/test";

import { ADMIN, ADMIN_STATE, VIEWER, VIEWER_STATE } from "./accounts";
import { build, get, post, send } from "./api";
import { SAMPLE } from "./fixtures";

// The stack stays up between runs, so each step finds what an earlier run has left and goes on from there.
setup("sign in and seed the sample project", async ({ request, playwright }) => {
  setup.setTimeout(900_000);
  await post(request, "/session/create", ADMIN);
  await request.storageState({ path: ADMIN_STATE });

  const viewer = await playwright.request.newContext();
  const known = await send(viewer, "/session/create", VIEWER);
  if (!known.ok()) await post(viewer, "/account/create", { name: "Viewer", ...VIEWER });
  await viewer.storageState({ path: VIEWER_STATE });
  await viewer.dispose();

  const find = async () =>
    (await get(request, "/projects")).projects.find((project: { slug: string }) => project.slug === SAMPLE);
  if (!(await find())) await post(request, "/projects/create", { slug: SAMPLE, template: "churn" });

  const { roles } = await get(request, "/roles");
  const role = roles.find(({ name }: { name: string }) => name === "viewer").id;
  await post(request, `/projects/${SAMPLE}/members/create`, { kind: "person", principal: VIEWER.email, role });

  // The first build also installs the Python environment of the project. No test should wait for that.
  if ((await find()).health.last_run?.status !== "succeeded") {
    const run = await build(request, SAMPLE, "prod");
    expect(run.status, JSON.stringify(run.nodes)).toBe("succeeded");
  }
});
