import { expect, test } from "vitest";

import { fieldLabel, placeOf, typeGroups } from "./connection-types";

test("types come in groups, and unknown ones last", () => {
  const groups = typeGroups(["s3", "sftp", "mysql", "local"]);
  expect(groups.map(({ title, types }) => [title, types.map(({ type }) => type)])).toEqual([
    ["Files", ["local", "s3"]],
    ["Databases", ["mysql"]],
    ["Others", ["sftp"]],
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

test("a binding says where it leads", () => {
  expect(placeOf({ bucket: "lake/raw", region: "eu" })).toBe("lake/raw");
  expect(placeOf({ host: "db.example.com", port: "3306", database: "shop" })).toBe("db.example.com/shop");
  expect(placeOf({ account: "acme-one", database: "SHOP" })).toBe("acme-one/SHOP");
  expect(placeOf({ project: "acme" })).toBe("acme");
  expect(placeOf({ uri: "https://catalog.example.com", warehouse: "prod" })).toBe("https://catalog.example.com");
  expect(placeOf({ root: "/var/lib/datenstrecke/data/shop/lake" })).toBe("shop/lake");
});
