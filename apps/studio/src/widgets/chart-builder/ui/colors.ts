/** The first one is what the other charts of the Studio are drawn in. */
const COLORS = ["var(--chart-2)", "var(--chart-1)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

export const colorOf = (name: string, index: number) =>
  name === "Other" ? "var(--muted-foreground)" : (COLORS[index] ?? "var(--muted-foreground)");

/** One hue from pale to strong, for a value between 0 and 1. */
export const tintOf = (part: number) =>
  `color-mix(in oklab, var(--chart-2) ${Math.round(8 + part * 92)}%, var(--card))`;
