import { expect, SAMPLE, test } from "./fixtures";

const P = `/projects/${SAMPLE}`;
const PAGES = [
  ["/", "Projects"],
  ["/inbox", "Inbox"],
  ["/account", "Account"],
  ["/roles", "Roles"],
  ["/access", "Access"],
  ["/pools", "Pools"],
  ["/system", "System"],
  [`${P}/runs`, "Runs"],
  [`${P}/datasets`, "Datasets"],
  [`${P}/datasets/features`, "features"],
  [`${P}/models`, "Models"],
  [`${P}/models/churn_model`, "churn_model"],
  [`${P}/checks`, "Checks"],
  [`${P}/triggers`, "Triggers"],
  [`${P}/notebooks`, "Notebooks"],
  [`${P}/changes`, /Changes/],
  [`${P}/settings/general`, "General"],
  [`${P}/settings/parameters`, "Parameters"],
  [`${P}/settings/python`, "Python environment"],
  [`${P}/settings/connections`, "Connections"],
  [`${P}/settings/notifications`, "Notifications"],
  [`${P}/settings/members`, "Members"],
  [`${P}/settings/branches`, "Branches"],
  [`${P}/settings/audit`, "Audit log"],
] as const;

const SIZES = [
  { width: 1440, height: 900 },
  { width: 1024, height: 768 },
  { width: 390, height: 844 },
];

for (const [path, title] of PAGES) {
  test(`${path} fits every window and logs no error`, async ({ page }) => {
    const problems: string[] = [];
    page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
    page.on("pageerror", (error) => problems.push(error.message));
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await expect.poll(() => page.evaluate(tooWide), `too wide for ${size.width} pixels`).toEqual([]);
    }
    expect(problems).toEqual([]);
  });
}

/** What is wider than its place: the page, the bar at the top or what is below it. Runs in the browser. */
function tooWide() {
  const bar = document.querySelector("header");
  return [document.documentElement, bar, bar?.nextElementSibling]
    .filter((item) => item && item.scrollWidth > item.clientWidth + 1)
    .map((item) => item?.tagName);
}
