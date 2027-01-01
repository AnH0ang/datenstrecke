import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, expect, test } from "vitest";

import { Servers } from "./servers.ts";

let folder: string;
let path: string;

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), "desktop "));
  path = join(folder, "servers.json");
});

afterEach(() => rmSync(folder, { recursive: true, force: true }));

test("the server that was used last is the first one, also after a restart", () => {
  const servers = new Servers(path);
  servers.use("https://a.example.com");
  servers.use("https://b.example.com");
  servers.use("https://a.example.com");

  expect(new Servers(path).list).toEqual(["https://a.example.com", "https://b.example.com"]);

  servers.remove("https://a.example.com");

  expect(new Servers(path).list).toEqual(["https://b.example.com"]);
});

test.each(["", "{ half", '{"a": 1}'])("a file with %j in it starts a new list", (text) => {
  writeFileSync(path, text);

  expect(new Servers(path).list).toEqual([]);
});

test("an address that nobody could have entered is left out", () => {
  writeFileSync(path, JSON.stringify(["http://data.example.com", "file:///etc", "https://data.example.com"]));

  expect(new Servers(path).list).toEqual(["https://data.example.com"]);
});
