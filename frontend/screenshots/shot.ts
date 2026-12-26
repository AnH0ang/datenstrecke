import { type APIRequestContext, expect, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

/** The project that the documentation walks through. Its name shows in every picture. */
export const PROJECT = "churn";
/** The branch that a new project opens on. */
export const BRANCH = "first-steps";

const IMAGES = fileURLToPath(new URL("../../docs/images/", import.meta.url));

/** One picture of the window, once nothing loads or moves any more. */
export async function shot(page: Page, name: string) {
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
  // Toasts cover the corner of the page, and say nothing that the documentation needs.
  await page.addStyleTag({ content: "[data-sonner-toaster] { display: none !important }" });
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${IMAGES}${name}.png`, animations: "disabled", caret: "hide" });
}

type Run = { id: string; status: string };

/** The newest run of an environment, once it has ended or waits for a person. */
export async function settled(request: APIRequestContext, env: string, waiting = false): Promise<Run> {
  for (let attempt = 0; attempt < 200; attempt++) {
    const answer = await request.get(`/api/v1/projects/${PROJECT}/runs`, { params: { env } });
    const run = ((await answer.json()).results as Run[])[0];
    if (run && !["queued", "running"].includes(run.status)) return run;
    if (run && waiting) {
      const detail = await (
        await request.get(`/api/v1/projects/${PROJECT}/runs/${run.id}`, { params: { env } })
      ).json();
      if ((detail.nodes as { status: string }[]).some((node) => node.status === "waiting")) return run;
    }
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
  throw new Error(`The newest run in ${env} did not end`);
}
