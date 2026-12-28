import { expect, test } from "@playwright/test";

test("a chosen look applies at once, stays, and can be reset", async ({ page }) => {
  const studio = page.locator("html");
  const choose = (name: string) => page.getByRole("radio", { name, exact: true }).click();
  await page.goto("/appearance");
  await expect(page.getByRole("button", { name: "Reset to default" })).toBeDisabled();

  await choose("Dark");
  await choose("Moss");
  await choose("Orange");
  await choose("Inter");
  await choose("Large");
  await expect(studio).toHaveClass(/dark/);
  await expect(studio).toHaveAttribute("data-palette", "moss");
  await expect(studio).toHaveCSS("--main", "#ff9a3d");
  await expect(studio).toHaveCSS("font-size", "18px");
  await expect(page.locator("body")).toHaveCSS("font-family", /^"Inter Variable"/);

  // Without the Studio, the page of the server alone has to keep a dark page from flashing white.
  await page.route("**/static/studio/**", (route) =>
    route.request().resourceType() === "script" ? route.abort() : route.continue(),
  );
  await page.goto("/account");
  await expect(studio).toHaveClass(/dark/);
  await expect(studio).toHaveAttribute("data-palette", "moss");
  await page.unroute("**/static/studio/**");

  await page.goto("/appearance");
  await expect(page.getByRole("radio", { name: "Moss" })).toBeChecked();
  await page.getByRole("button", { name: "Reset to default" }).click();
  await expect(page.getByRole("radio", { name: "Paper" })).toBeChecked();
  await expect(studio).not.toHaveClass(/dark/);
  await expect(studio).toHaveCSS("font-size", "16px");
});

test("a dark accent is lightened until its text can be read", async ({ page }) => {
  await page.goto("/appearance");
  await page.getByLabel("Code of the accent").fill("#7a0019");
  await expect(page.getByText(/^Shown as #/)).toBeVisible();
  await expect(page.locator("html")).not.toHaveCSS("--main", "#7a0019");
});
