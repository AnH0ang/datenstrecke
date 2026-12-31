import { expect, test } from "vitest";

import { fieldLabel, fieldNeed, fieldOrder, placeOf, typeGroups, valueLabel } from "./connection-types";

test("types come in groups, and unknown ones last", () => {
  const groups = typeGroups([
    "s3",
    "ftp",
    "hubspot",
    "mysql",
    "local",
    "rest",
    "sharepoint",
    "sftp",
    "webdav",
    "google_sheets",
  ]);
  expect(groups.map(({ title, types }) => [title, types.map(({ type }) => type)])).toEqual([
    ["Files", ["local", "s3", "sharepoint", "webdav", "sftp"]],
    ["Business applications", ["google_sheets", "hubspot"]],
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
  expect(
    ["token_url", "client_id", "client_secret", "scope"].map((name) => fieldNeed("rest", name, { sign_in: "oauth" })),
  ).toEqual(["required", "required", "optional", "optional"]);
  expect(fieldNeed("mysql", "user", {})).toBe("optional");
  expect([valueLabel("sign_in", "basic"), valueLabel("encryption", "verified")]).toEqual([
    "A user and a password",
    "Verified",
  ]);
});

test("the fields of an SSH server come last, and only with one", () => {
  const fields = fieldOrder([
    ["ssh_host", 1],
    ["ssh_user", 2],
    ["host", 3],
    ["user", 4],
  ]);
  expect(fields.map(([name]) => name)).toEqual(["host", "user", "ssh_host", "ssh_user"]);
  const need = (ssh_host: string) =>
    ["ssh_host", "ssh_user", "ssh_password"].map((name) => fieldNeed("mysql", name, { ssh_host }));
  expect(need("")).toEqual(["optional", "hidden", "hidden"]);
  expect(need("jump.example.com")).toEqual(["optional", "required", "optional"]);
  expect(["ssh_host", "ssh_host_key"].map(fieldLabel)).toEqual(["SSH server", "SSH host key"]);
});

test("a binding says where it leads", () => {
  expect(placeOf({ bucket: "lake/raw", region: "eu" })).toBe("lake/raw");
  expect(placeOf({ host: "db.example.com", port: "3306", database: "shop" })).toBe("db.example.com/shop");
  expect(placeOf({ account: "acme-one", database: "SHOP" })).toBe("acme-one/SHOP");
  expect(placeOf({ project: "acme" })).toBe("acme");
  expect(placeOf({ uri: "https://catalog.example.com", warehouse: "prod" })).toBe("https://catalog.example.com");
  expect(placeOf({ host: "sftp.example.com", port: "22", root: "/exports" })).toBe("sftp.example.com/exports");
  expect(placeOf({ host: "sftp.example.com" })).toBe("sftp.example.com");
  expect(placeOf({ url: "https://cloud.test/dav", root: "/exports" })).toBe("https://cloud.test/dav/exports");
  const site = "https://contoso.sharepoint.com/sites/Finance";
  expect(placeOf({ site, tenant: "contoso.com" })).toBe("contoso.sharepoint.com/sites/Finance");
  expect(placeOf({ site, library: "Archive", root: "/2026" })).toBe(
    "contoso.sharepoint.com/sites/Finance/Archive/2026",
  );
  expect(placeOf({ spreadsheet: "1BxiMVs0XRA5nFMd" })).toBe("1BxiMVs0XRA5nFMd");
  expect(placeOf({ root: "/var/lib/datenstrecke/data/shop/lake" })).toBe("shop/lake");
});
