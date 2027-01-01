import { createServer, type RequestListener, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, expect, test } from "vitest";

import { networkTrouble, serverCheck } from "./check.ts";

let server: Server | undefined;

/** A server that answers everything alike. */
async function serve(listener: RequestListener): Promise<string> {
  server = createServer(listener);
  await new Promise<void>((resolve) => server?.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
}

afterEach(() => new Promise((resolve) => (server ? server.close(resolve) : resolve(undefined))));

test("a datenstrecke says how people sign in there", async () => {
  let asked = "";
  const address = await serve((request, response) => {
    asked = request.url ?? "";
    response.end(JSON.stringify({ user: null, password_sign_in: false, providers: [] }));
  });

  expect(await serverCheck(address, fetch)).toEqual({ trouble: null, titleBar: false });
  expect(asked).toBe("/api/v1/session");
});

test("a newer one says that its Studio draws the bar of the window", async () => {
  const session = { user: null, password_sign_in: true, providers: [], title_bar: true };
  const address = await serve((_request, response) => response.end(JSON.stringify(session)));

  expect(await serverCheck(address, fetch)).toEqual({ trouble: null, titleBar: true });
});

test.each(["<!doctype html><title>A blog</title>", "[]", "null", '{"user": null}'])(
  "%s is the answer of something else",
  async (body) => {
    const address = await serve((_request, response) => response.end(body));

    expect(await serverCheck(address, fetch)).toEqual({ trouble: { kind: "foreign", detail: "" }, titleBar: false });
  },
);

test("a proxy whose server still starts says so", async () => {
  const address = await serve((_request, response) => response.writeHead(502).end());

  expect(await serverCheck(address, fetch)).toMatchObject({ trouble: { kind: "failing", detail: "HTTP 502" } });
});

test.each([
  ["net::ERR_NAME_NOT_RESOLVED", { kind: "unreachable", detail: "ERR_NAME_NOT_RESOLVED" }],
  ["net::ERR_CERT_AUTHORITY_INVALID", { kind: "certificate", detail: "ERR_CERT_AUTHORITY_INVALID" }],
  ["ERR_CONNECTION_REFUSED", { kind: "unreachable", detail: "ERR_CONNECTION_REFUSED" }],
  ["Attempted to redirect, but redirect policy was 'error'", { kind: "redirected", detail: "" }],
])("%s has a reason that somebody can act on", (message, trouble) => {
  expect(networkTrouble(message)).toEqual(trouble);
});
