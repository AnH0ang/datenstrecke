import { describe, expect, it } from "vitest";

import { type Example, found, groups, patternsSuggest } from "./pattern";

const mark = (text: string, part: string): Example => {
  const start = text.indexOf(part);
  return { text, start, end: start + part.length };
};
const REPORTS = ["Bike 12: chain is off", "Bike 7: brake", "bike no. 31: tyre", "no number"];

describe("patterns from examples", () => {
  it("finds the number in a sentence", () => {
    const [best] = patternsSuggest([mark("Bike 12: chain is off", "12")], REPORTS);
    expect(best).toEqual({ pattern: "(\\d+)", hits: 3 });
  });

  it("uses what stands around it when the text has several numbers", () => {
    const texts = ["order 5 id=77;", "order 6 id=8;"];
    const [best] = patternsSuggest([mark("order 5 id=77;", "77")], texts);
    expect(texts.map((text) => found(best!.pattern, text)[0])).toEqual(["77", "8"]);
  });

  it("learns from a second example", () => {
    const texts = ["anna@example.com", "ben.b@mail.org"];
    const one = mark("anna@example.com", "example.com");
    const suggestions = patternsSuggest([one, mark("ben.b@mail.org", "mail.org")], texts);
    expect(texts.map((text) => found(suggestions[0]!.pattern, text)[0])).toEqual(["example.com", "mail.org"]);
  });

  it("gives nothing without a marked part", () => {
    expect(patternsSuggest([{ text: "abc", start: 1, end: 1 }], ["abc"])).toEqual([]);
    expect(patternsSuggest([], ["abc"])).toEqual([]);
  });

  it("escapes what has a meaning in a pattern", () => {
    const [best] = patternsSuggest([mark("cost (net): 5 of 9", "5")], ["cost (net): 5 of 9"]);
    expect(found(best!.pattern, "cost (net): 5 of 9")).toEqual(["5"]);
  });

  it("counts the brackets", () => {
    expect(groups("(a)(?:b)(c)")).toBe(2);
    expect(groups("(?i)^bike (\\d+)")).toBe(1);
    expect(groups("(a")).toBe(0);
  });
});
