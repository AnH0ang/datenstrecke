/** What the form of a forecast knows about columns, countries and lists of numbers. */
import type { Value } from "@/entities/flow";

const ROLES = ["target", "time", "series", "known", "observed"];

/** The columns that have another task in this forecast. Each column can have one only. */
export const takenBy = (value: Value, role: string): string[] =>
  ROLES.filter((name) => name !== role)
    .flatMap((name) => value[name] ?? [])
    .map(String);

/** `1, 2, 7` as numbers, each once and in their order. What is none is left out. */
export const numbersParse = (text: string): number[] =>
  [...new Set(text.split(/[\s,;]+/).map(Number))]
    .filter((number) => Number.isInteger(number) && number > 0)
    .toSorted((a, b) => a - b);

const LETTERS = Array.from("ABCDEFGHIJKLMNOPQRSTUVWXYZ");
/** Codes that a browser has a name for although they are no country: regions, tests and states that are gone. */
const NO_COUNTRY = new Set(
  "AC AN BU CP CQ CS DD DG DY EA EU EZ FX HV IC NH NT QO RH SU TA TP UK UN VD XA XB XK YD YU ZR ZZ".split(" "),
);

let known: { code: string; name: string }[] | undefined;

/** Every country by its name in English. The check says when nobody has written down its holidays. */
export function countries(): { code: string; name: string }[] {
  if (known) return known;
  const names = new Intl.DisplayNames("en", { type: "region", fallback: "none" });
  known = LETTERS.flatMap((first) => LETTERS.map((second) => first + second))
    .filter((code) => !NO_COUNTRY.has(code))
    .flatMap((code) => {
      const name = names.of(code);
      return name ? [{ code, name }] : [];
    })
    .toSorted((a, b) => a.name.localeCompare(b.name));
  return known;
}
