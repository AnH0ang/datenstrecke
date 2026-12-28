/** The parameters behind the question mark of web addresses, the most frequent ones first. */
export function paramsFind(values: { value: string; count: number }[]): string[] {
  const found = new Map<string, number>();
  for (const { value, count } of values) {
    const query = /\?([^#\s]*)/.exec(value)?.[1] ?? "";
    for (const name of new Set(query.split("&").map((part) => part.split("=")[0] ?? "")))
      if (name && query.includes("=")) found.set(name, (found.get(name) ?? 0) + count);
  }
  return [...found].toSorted(([, one], [, other]) => other - one).map(([name]) => name);
}
