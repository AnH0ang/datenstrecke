import { test as base } from "@playwright/test";
import { randomUUID } from "node:crypto";

import { post } from "./api";

/** The example project, built once in prod by the setup. Tests only read it, or work on a branch of their own. */
export const SAMPLE = "sample";

/** A name that no other test and no earlier run has used. */
export const unique = (kind: string) => `${kind}-${randomUUID().slice(0, 8)}`;

type Fixtures = {
  /** A branch of the sample project for one test, so that tests run side by side, and again on the same stack. */
  branch: string;
  /** A project for one test, for what changes main or prod. */
  project: string;
};

export const test = base.extend<Fixtures>({
  branch: async ({ request }, use) => {
    const name = unique("branch");
    await post(request, `/projects/${SAMPLE}/branches/create`, { name, start: "main" });
    await use(name);
  },
  project: async ({ request }, use) => {
    const slug = unique("project");
    await post(request, "/projects/create", { slug, template: "churn" });
    // The first check of a project installs its Python environment. No test should wait for that.
    await post(request, `/projects/${slug}/check`, {}, { env: "prod" });
    await use(slug);
  },
});

export { expect } from "@playwright/test";
