/** What a reader wants to see of a column: some of its values, or what lies between two of them. */
export type Choice = { column: string; values?: string[]; low?: string; high?: string };

/**
 * Whether a report opens for editing, as a new one does, or on the whole screen, where nobody edits it. What a reader
 * chose in its filters is a part of the address too, so a link shows somebody else the same numbers.
 */
export type ReportSearch = { edit?: boolean; full?: boolean; show?: Choice[] };

export function choicesRead(value: unknown): Choice[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item: Partial<Choice> | null) => {
    if (typeof item?.column !== "string") return [];
    const choice: Choice = { column: item.column };
    const values = Array.isArray(item.values) ? item.values.filter((name) => typeof name === "string") : [];
    if (values.length) choice.values = values;
    // A number in an address is no text any more.
    for (const end of ["low", "high"] as const)
      if (["string", "number"].includes(typeof item[end]) && item[end] !== "") choice[end] = String(item[end]);
    return choice.values || choice.low || choice.high ? [choice] : [];
  });
}

export function reportSearchRead(search: Record<string, unknown>): ReportSearch {
  if (search.edit === true) return { edit: true };
  const show = choicesRead(search.show);
  return { ...(search.full === true ? { full: true } : {}), ...(show.length ? { show } : {}) };
}
