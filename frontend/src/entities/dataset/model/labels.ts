import { t } from "@lingui/core/macro";

/** Whether others should build on a dataset. */
export const TRUST = {
  "": t`No label`,
  certified: t`Certified`,
  deprecated: t`Deprecated`,
} as const;
export type Trust = keyof typeof TRUST;

/** What the address of the list of datasets holds: which ones to show. */
export type LabelSearch = { owner?: string; tag?: string; trust?: "certified" | "deprecated" };

export function labelSearchRead(search: Record<string, unknown>): LabelSearch {
  const found: LabelSearch = {};
  if (typeof search.owner === "string" && search.owner) found.owner = search.owner;
  // A tag such as 2026 comes out of the address as a number.
  if (typeof search.tag === "string" || typeof search.tag === "number") found.tag = String(search.tag);
  if (search.trust === "certified" || search.trust === "deprecated") found.trust = search.trust;
  return found;
}

type Labelled = { owner: string; tags: string[]; trust: string };

export const labelsFit = (item: Labelled, { owner, tag, trust }: LabelSearch) =>
  (!owner || item.owner === owner) && (!tag || item.tags.includes(tag)) && (!trust || item.trust === trust);

/** Every owner and every tag that is in use, for a filter or for a field. */
export function labelsKnown(items: Labelled[]) {
  const sorted = (values: string[]) => [...new Set(values)].filter(Boolean).toSorted((a, b) => a.localeCompare(b));
  return { owners: sorted(items.map((item) => item.owner)), tags: sorted(items.flatMap((item) => item.tags)) };
}

/** The labels as the search over all projects finds them: `tag:money`, `owner:anna` or `trust:certified`. */
export const labelsText = ({ owner, tags, trust }: Labelled) =>
  [...tags.map((tag) => `tag:${tag}`), owner && `owner:${owner}`, trust && `trust:${trust}`].filter(Boolean).join(" ");

/** Tags as somebody types them into one field. */
export const tagsRead = (text: string) => [
  ...new Set(
    text
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean),
  ),
];
