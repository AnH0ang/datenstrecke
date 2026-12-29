import { describe, expect, it } from "vitest";

import { dateRead, formatsDetect } from "./dates";

describe("date formats", () => {
  it("finds the formats of a mixed column", () => {
    const found = formatsDetect(["24.12.2026 18:05", "2026-12-25T09:30", "26.12.2026 07:00", "yesterday"]);
    expect(found.map(({ format, to, hits }) => [format, to, hits])).toEqual([
      ["%d.%m.%Y %H:%M", "datetime", 2],
      ["%Y-%m-%dT%H:%M", "datetime", 1],
    ]);
    expect(found[0]?.date).toBe("24 Dec 2026, 18:05");
  });

  it("offers both readings as long as both fit, and one once a day is above 12", () => {
    expect(formatsDetect(["03/04/2026"]).map((item) => [item.format, item.date])).toEqual([
      ["%d/%m/%Y", "3 Apr 2026"],
      ["%m/%d/%Y", "4 Mar 2026"],
    ]);
    expect(formatsDetect(["03/04/2026", "03/25/2026"])[0]?.format).toBe("%m/%d/%Y");
  });

  it("knows which days there are", () => {
    expect(dateRead("31.02.2026", "%d.%m.%Y")).toBeNull();
    expect(dateRead("29.02.2024", "%d.%m.%Y")).toBe("29 Feb 2024");
    expect(dateRead("25:00", "%H:%M")).toBeNull();
    expect(dateRead("Jan 5, 2026", "%b %d, %Y")).toBe("5 Jan 2026");
    expect(dateRead("1.2.70", "%d.%m.%y")).toBe("1 Feb 1970");
  });
});
