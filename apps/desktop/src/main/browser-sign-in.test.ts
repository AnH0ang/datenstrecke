import { createHash } from "node:crypto";
import { expect, test } from "vitest";

import { BrowserSignIn } from "./browser-sign-in.ts";

const SERVER = "https://data.example.com";

/** The link that the page of the server opens. */
const answer = (page: string, code = "one") =>
  `datenstrecke://sign-in?${new URLSearchParams({ code, state: new URL(page).searchParams.get("state") ?? "" })}`;

test("the browser gets the hash of a secret, and the app keeps the secret", () => {
  const signIn = new BrowserSignIn();
  const page = signIn.begin(SERVER, "/projects/churn");

  expect(page).toMatch(/^https:\/\/data\.example\.com\/desktop-sign-in\?challenge=[\w-]{43}&state=[\w-]{43}$/);
  const ticket = signIn.take(answer(page));

  expect(ticket).toMatchObject({ server: SERVER, to: "/projects/churn", code: "one" });
  const hash = createHash("sha256").update(ticket!.verifier).digest("base64url");
  expect(new URL(page).searchParams.get("challenge")).toBe(hash);
  expect(page).not.toContain(ticket!.verifier);
});

test("a link works once", () => {
  const signIn = new BrowserSignIn();
  const link = answer(signIn.begin(SERVER, "/"));

  expect(signIn.take(link)).not.toBeNull();
  expect(signIn.take(link)).toBeNull();
});

test("a link that nobody asked for changes nothing", () => {
  const signIn = new BrowserSignIn();
  const old = signIn.begin(SERVER, "/");
  const page = signIn.begin(SERVER, "/");

  for (const link of [
    answer(old),
    "datenstrecke://sign-in?code=one&state=guess",
    "datenstrecke://sign-in?code=one",
    answer(page, ""),
    answer(page).replace("sign-in", "open"),
    answer(page).replace("datenstrecke:", "https:"),
    "no link",
  ]) {
    expect(signIn.take(link)).toBeNull();
  }
  expect(signIn.take(answer(page))).not.toBeNull();
});
