import { test } from "./fixtures";

const CODE = `import polars as pl


def run_features(features: pl.LazyFrame) -> pl.LazyFrame:
    """The customers who spend most, by plan."""
    rank = pl.col("spend").rank("ordinal", descending=True).over("plan")
    return (
        features.with_columns(rank=rank)
        .filter(pl.col("rank") <= 3)
        .select("plan", "rank", "customer_id", "country", "spend", "n_events")
        .sort("plan", "rank")
    )
`;

test("python editor", async ({ open, page, context, shot }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open("");
  await page.locator('.react-flow__node[data-id="features"]').click();
  await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
  await page.keyboard.type("python");
  await page.getByRole("option", { name: /^python/ }).click();
  await page.getByRole("link", { name: "Full editor" }).click();
  const run = page.getByRole("button", { name: /^Run/ });
  await run.waitFor();
  // Pasted, because the editor indents lines that are typed.
  await page.evaluate((code) => navigator.clipboard.writeText(code), CODE);
  await page.locator(".view-lines").click();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.press("ControlOrMeta+v");
  await run.click();
  // The columns of the input come from the check.
  await page.getByRole("listitem").filter({ hasText: "days_since_seen" }).waitFor();
  await shot("python-editor", page.getByRole("cell", { name: "basic" }).first());
});
