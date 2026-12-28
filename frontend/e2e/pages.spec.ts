import { expect, test } from "@playwright/test";

import { PROJECT } from "./project";

const P = `/projects/${PROJECT}`;
const PAGES = [
  ["/", "Projects"],
  ["/inbox", "Inbox"],
  ["/account", "Account"],
  ["/appearance", "Appearance"],
  ["/roles", "Roles"],
  ["/access", "Access"],
  ["/pools", "Pools"],
  ["/system", "System"],
  [`${P}/overview`, PROJECT],
  [`${P}/runs`, "Runs"],
  [`${P}/datasets`, "Datasets"],
  [`${P}/datasets/features`, "features"],
  [`${P}/query`, "Query"],
  [`${P}/reports`, "Reports"],
  [`${P}/models`, "Models"],
  [`${P}/checks`, "Checks"],
  [`${P}/triggers`, "Triggers"],
  [`${P}/notebooks`, "Notebooks"],
  [`${P}/changes`, /Changes/],
  [`${P}/settings/general`, "General"],
  [`${P}/settings/parameters`, "Parameters"],
  [`${P}/settings/python`, "Python environment"],
  [`${P}/settings/connections`, "Connections"],
  [`${P}/settings/assistant`, "Assistant"],
  [`${P}/settings/notifications`, "Notifications"],
  [`${P}/settings/members`, "Members"],
  [`${P}/settings/branches`, "Branches"],
  [`${P}/settings/audit`, "Audit log"],
] as const;

for (const [width, height] of [
  [1440, 900],
  [1024, 768],
  [390, 844],
] as const) {
  test(`every page fits ${width} pixels and logs no error`, async ({ page }) => {
    const problems: string[] = [];
    page.on("console", (message) => message.type() === "error" && problems.push(`${page.url()}: ${message.text()}`));
    page.on("pageerror", (error) => problems.push(`${page.url()}: ${error.message}`));
    await page.setViewportSize({ width, height });
    for (const [path, title] of PAGES) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      const wider = await page.evaluate(() => {
        const own = document.documentElement;
        const bar = document.querySelector("header");
        const main = bar?.nextElementSibling;
        return [own, bar, main]
          .filter((item) => item && item.scrollWidth > item.clientWidth + 1)
          .map((item) => item?.tagName);
      });
      expect.soft(wider, `${path} is wider than the window`).toEqual([]);
    }
    expect(problems).toEqual([]);
  });
}
