import { BIKES, test } from "./fixtures";

test("connections", async ({ open, page, shot }) => {
  await open("/settings/connections");
  await shot("connections", page.getByRole("button", { name: "Actions for lake" }));

  await page.getByRole("button", { name: "Add connection" }).click();
  await page.getByLabel("Name").fill("raw_events");
  await page.getByLabel("Description").fill("Event exports of the web shop");
  await page.getByLabel("Bucket").fill("acme-lake/raw");
  await page.getByLabel("Region").fill("eu-central-1");
  await shot("connection-add", page.getByRole("dialog"));
});

test("parameters", async ({ open, page, shot }) => {
  await open("/settings/parameters");
  await shot("parameters", page.getByRole("cell", { name: "train_start" }));
});

test("notifications", async ({ open, page, shot }) => {
  await open("/settings/notifications", "prod", BIKES);
  await shot("notifications", page.getByRole("button", { name: "Actions for workshop" }));
});

test("members", async ({ open, page, shot }) => {
  await open("/settings/members");
  await shot("members", page.getByRole("cell", { name: "admin", exact: true }));

  await page.getByRole("button", { name: "Add member" }).click();
  await shot("member-add", page.getByRole("dialog"));
});

test("branches", async ({ open, page, shot }) => {
  await open("/settings/branches");
  await shot("branches", page.getByRole("cell", { name: "first-steps" }));
});

test("audit log", async ({ open, page, shot }) => {
  await open("/settings/audit");
  await shot("audit-log", page.getByRole("cell", { name: "allowed" }).first());
});
