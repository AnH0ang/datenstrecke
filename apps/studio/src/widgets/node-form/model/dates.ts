/** Which formats fit dates that are written as text. */

export type DateKind = "date" | "datetime" | "time";
export type Reading = { format: string; to: DateKind; hits: number; text: string; date: string };

const MONTHS = "January February March April May June July August September October November December".split(" ");
const SHORT = MONTHS.map((name) => name.slice(0, 3));

const PARTS: Record<string, string> = {
  Y: "(?<Y>\\d{4})",
  y: "(?<y>\\d{2})",
  m: "(?<m>\\d{1,2})",
  d: "(?<d>\\d{1,2})",
  H: "(?<H>\\d{1,2})",
  M: "(?<M>\\d{2})",
  S: "(?<S>\\d{2})",
  B: `(?<B>${MONTHS.join("|")})`,
  b: `(?<b>${SHORT.join("|")})`,
};

const DAYS = [
  "%Y-%m-%d",
  "%d.%m.%Y",
  "%d/%m/%Y",
  "%m/%d/%Y",
  "%d-%m-%Y",
  "%Y/%m/%d",
  "%Y%m%d",
  "%d.%m.%y",
  "%d/%m/%y",
  "%m/%d/%y",
  "%d %b %Y",
  "%d %B %Y",
  "%b %d, %Y",
  "%B %d, %Y",
];
const TIMES = [" %H:%M:%S", " %H:%M", "T%H:%M:%S", "T%H:%M", "T%H:%M:%SZ"];
const CANDIDATES: { format: string; to: DateKind }[] = [
  ...DAYS.map((format) => ({ format, to: "date" as const })),
  ...DAYS.flatMap((day) => TIMES.map((time) => ({ format: `${day}${time}`, to: "datetime" as const }))),
  { format: "%H:%M:%S", to: "time" },
  { format: "%H:%M", to: "time" },
];

const expressions = new Map<string, RegExp>();
function expression(format: string): RegExp {
  const known = expressions.get(format);
  if (known) return known;
  const source = format
    .replaceAll(/[.*+?^${}()|[\]\\]/g, "\\$&")
    .replaceAll(/%([A-Za-z])/g, (whole, part: string) => PARTS[part] ?? whole);
  const made = new RegExp(`^${source}$`);
  expressions.set(format, made);
  return made;
}

/** A text as this format reads it, in words. Null when it does not fit. */
export function dateRead(text: string, format: string): string | null {
  const parts = expression(format).exec(text.trim())?.groups;
  if (!parts) return null;
  const [hour = 0, minute = 0, second = 0] = [parts.H, parts.M, parts.S].map((item) => Number(item ?? 0));
  if (hour > 23 || minute > 59 || second > 59) return null;
  const time =
    parts.H === undefined ? "" : `${String(hour).padStart(2, "0")}:${parts.M}${parts.S ? `:${parts.S}` : ""}`;
  if (parts.d === undefined) return time;
  const named = parts.B ? MONTHS.indexOf(parts.B) : parts.b ? SHORT.indexOf(parts.b) : Number(parts.m) - 1;
  const year = parts.Y ? Number(parts.Y) : 2000 + Number(parts.y) - (Number(parts.y) >= 70 ? 100 : 0);
  const date = new Date(Date.UTC(year, named, Number(parts.d)));
  // The 31st of February rolls over into March, so it is no date.
  if (date.getUTCMonth() !== named || date.getUTCDate() !== Number(parts.d)) return null;
  return [`${date.getUTCDate()} ${SHORT[named]} ${year}`, time].filter(Boolean).join(", ");
}

/** The formats that fit at least one text, the best ones first. */
export function formatsDetect(texts: string[], most = 4): Reading[] {
  return CANDIDATES.flatMap(({ format, to }) => {
    const fits = texts.flatMap((text) => {
      const date = dateRead(text, format);
      return date === null ? [] : [{ text, date }];
    });
    return fits[0] ? [{ format, to, hits: fits.length, ...fits[0] }] : [];
  })
    .toSorted((a, b) => b.hits - a.hits)
    .slice(0, most);
}
