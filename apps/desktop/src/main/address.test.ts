import { expect, test } from "vitest";

import { addressRead } from "./address.ts";

test.each([
  ["data.example.com", "https://data.example.com"],
  ["  https://Data.Example.com/projects/churn/overview?env=prod#top ", "https://data.example.com"],
  ["data.example.com:8443", "https://data.example.com:8443"],
  ["https://somebody:secret@data.example.com", "https://data.example.com"],
])("%s is the server %s", (typed, server) => {
  expect(addressRead(typed)).toEqual({ server });
});

test.each(["localhost:8080", "127.0.0.1:8080", "[::1]:8080", "studio.dstr.localhost:1355"])(
  "%s is this computer, so it is opened without encryption",
  (typed) => {
    expect(addressRead(typed)).toEqual({ server: `http://${typed}` });
    expect(addressRead(`https://${typed}`)).toEqual({ server: `https://${typed}` });
  },
);

test.each([
  "http://data.example.com",
  "http://192.168.1.5:8080",
  "http://localhost.example.com",
  "http://127.0.0.1.nip.io",
])("%s would send the password without encryption", (typed) => {
  expect(addressRead(typed)).toEqual({ problem: "insecure" });
});

test.each(["", "two words", "https://", "file:///etc/passwd", "javascript://data.example.com/%0aalert(1)"])(
  "%j is no address",
  (typed) => {
    expect(addressRead(typed)).toEqual({ problem: "invalid" });
  },
);
