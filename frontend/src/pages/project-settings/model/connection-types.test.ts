import { expect, test } from "vitest";

import { fieldLabel, fieldNeed, placeOf, typeGroups, valueLabel } from "./connection-types";

test("types come in groups, and unknown ones last", () => {
  const groups = typeGroups(["s3", "ftp", "mysql", "local", "rest", "sftp"]);
  expect(groups.map(({ title, types }) => [title, types.map(({ type }) => type)])).toEqual([
    ["Files", ["local", "s3", "sftp"]],
    ["Web", ["rest"]],
    ["Databases", ["mysql"]],
    ["Others", ["ftp"]],
  ]);
});

test("the names of fields are written out", () => {
  expect(["access_key_id", "http_path", "uri", "endpoint_url", "service_name"].map(fieldLabel)).toEqual([
    "Access key ID",
    "HTTP path",
    "URI",
    "Endpoint URL",
    "Service name",
  ]);
});

test("a sign-in asks only for what it needs", () => {
  const need = (sign_in: string) =>
    ["key_name", "key", "token", "user", "url"].map((name) => fieldNeed("rest", name, sign_in ? { sign_in } : {}));
  expect(need("")).toEqual(["hidden", "hidden", "hidden", "hidden", "optional"]);
  expect(need("header")).toEqual(["required", "optional", "hidden", "hidden", "optional"]);
  expect(need("bearer")).toEqual(["hidden", "hidden", "optional", "hidden", "optional"]);
  expect(fieldNeed("mysql", "user", {})).toBe("optional");
  expect([valueLabel("sign_in", "basic"), valueLabel("encryption", "verified")]).toEqual([
    "A user and a password",
    "Verified",
  ]);
});

test("a binding says where it leads", () => {
  expect(placeOf({ bucket: "lake/raw", region: "eu" })).toBe("lake/raw");
  expect(placeOf({ host: "db.example.com", port: "3306", database: "shop" })).toBe("db.example.com/shop");
  expect(placeOf({ account: "acme-one", database: "SHOP" })).toBe("acme-one/SHOP");
  expect(placeOf({ project: "acme" })).toBe("acme");
  expect(placeOf({ uri: "https://catalog.example.com", warehouse: "prod" })).toBe("https://catalog.example.com");
  expect(placeOf({ host: "sftp.example.com", port: "22", root: "/exports" })).toBe("sftp.example.com/exports");
  expect(placeOf({ host: "sftp.example.com" })).toBe("sftp.example.com");
  expect(placeOf({ root: "/var/lib/datenstrecke/data/shop/lake" })).toBe("shop/lake");
});
