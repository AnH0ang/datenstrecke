import { mkdtemp, readFile, rm, stat, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, expect, test } from "vitest";

import { portsFree } from "./ports.ts";
import { settingsLoad } from "./settings.ts";

let folder: string;
let path: string;

beforeEach(async () => {
  folder = await mkdtemp(join(tmpdir(), "desktop "));
  path = join(folder, "data", "settings.json");
});

afterEach(() => rm(folder, { recursive: true, force: true }));

test("the secrets and the port are made once, and only their owner can read them", async () => {
  const first = await settingsLoad(path, "Ada Löve");

  expect(first.email).toBe("ada-l-ve@localhost");
  expect(new Set([first.secretKey, first.databasePassword, first.password]).size).toBe(3);
  expect((await stat(path)).mode & 0o777).toBe(0o600);
  expect(await settingsLoad(path, "somebody else")).toEqual(first);
});

test("another port is taken when a program uses the one of the last time", async () => {
  const first = await settingsLoad(path, "ada");
  const server = createServer();
  await new Promise<void>((resolve) => server.listen(first.port, "127.0.0.1", resolve));

  const second = await settingsLoad(path, "ada");

  expect(second.port).not.toBe(first.port);
  expect(second.secretKey).toBe(first.secretKey);
  await new Promise((resolve) => server.close(resolve));
});

test("a file that cannot be read stops the start, and its secrets stay", async () => {
  await settingsLoad(path, "ada");
  await writeFile(path, "{ half");

  await expect(settingsLoad(path, "ada")).rejects.toThrow();
  expect(await readFile(path, "utf8")).toBe("{ half");
});

test("free ports are all different", async () => {
  expect(new Set(await portsFree()).size).toBe(5);
});
