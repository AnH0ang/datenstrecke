/** What a version of a clustering found, as the page shows it. */

import { t } from "@lingui/core/macro";

import type { Cluster, Trait, Trial } from "@/shared/api";
import { percent } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { LINES, short } from "@/widgets/evaluation-report";

/** The colour of the clusters that come after the ones with a colour of their own. */
const REST = "var(--muted-foreground)";
/** More colours could not be told apart, so every cluster also has its number. */
export const colorOf = (place: number): string => LINES[place]?.color ?? REST;

/** A smaller distance is hardly one. The engine says the same in `traits.py`. */
const FAR = 0.2;

const DAY = 86_400_000;
/** A value of a trait: an average, the share of the rows with a value, or a date that is counted in days. */
export function traitShow(trait: Pick<Trait, "kind">, value: number | null | undefined): string {
  if (value === null || value === undefined) return t`empty`;
  if (trait.kind === "date") return new Date(value * DAY).toISOString().slice(0, 10);
  return trait.kind === "share" ? percent(value) : short(value);
}

export const traitName = ({ feature, value, kind }: Pick<Trait, "feature" | "value" | "kind">): string =>
  kind === "share" ? t`${feature} is ${value}` : feature;

/** The traits that set one cluster apart the most. */
export const traitsOf = (traits: Trait[], place: number, count = 3): Trait[] =>
  traits
    .filter((trait) => Math.abs(trait.apart[place] ?? 0) >= FAR)
    .toSorted((a, b) => Math.abs(b.apart[place] ?? 0) - Math.abs(a.apart[place] ?? 0))
    .slice(0, count);

/** How much colour a cell of the profile gets, from 0 to 1. From two standard deviations on it is all of it. */
export const strengthOf = (apart: number): number => Math.min(Math.abs(apart) / 2, 1);

/** How a cluster lies to the others, in a sentence. */
export function apartTell(trait: Trait, place: number, name: string): string {
  const apart = trait.apart[place] ?? 0;
  const own = t`${traitName(trait)}: ${traitShow(trait, trait.inside[place])} in ${name}`;
  const others = t`${traitShow(trait, trait.outside[place])} in the others`;
  const far = short(Math.abs(apart));
  return `${own}, ${others}. ${apart < 0 ? t`${far} standard deviations less` : t`${far} standard deviations more`}`;
}

/** The silhouette for each number of clusters that was tried, in the order of the numbers. */
export const triedOf = (trials: Trial[]): { clusters: number; silhouette: number }[] =>
  trials
    .flatMap((trial) => {
      const [number] = Object.values(trial.params);
      return typeof number === "number" ? [{ clusters: number, silhouette: trial.value }] : [];
    })
    .toSorted((a, b) => a.clusters - b.clusters);

/** The middle of the points of each cluster on the map, where its number stands. */
export function middlesOf(points: number[][], count: number): { x: number; y: number; place: number }[] {
  return Array.from({ length: count }, (_, place) => place).flatMap((place) => {
    const own = points.filter((point) => point[2] === place);
    if (!own.length) return [];
    const mean = (at: number) => own.reduce((sum, point) => sum + (point[at] ?? 0), 0) / own.length;
    return [{ x: mean(0), y: mean(1), place }];
  });
}

/** What the flow has to say so that clusters are called like that. A name that says nothing new is left out. */
export const namesOf = (names: string[]): Record<string, string> | undefined => {
  const given = names.flatMap((name, place): [string, string][] => {
    const text = name.trim();
    return text && text !== usualName(place) ? [[String(place + 1), text]] : [];
  });
  return given.length ? Object.fromEntries(given) : undefined;
};
export const usualName = (place: number) => t`Cluster ${place + 1}`;

/**
 * The name of each cluster, empty for one that nobody named. What the flow says counts, because it can be newer than
 * the version. A flow without names leaves the ones of the version.
 */
export const namesNow = (clusters: Pick<Cluster, "name">[], flow: unknown): string[] =>
  clusters.map(({ name }, place) =>
    flow === undefined
      ? name === usualName(place)
        ? ""
        : name
      : textOf((flow as Record<string, unknown> | null)?.[String(place + 1)]),
  );

/** Why these names cannot be used. Two clusters with one name could not be told apart. */
export function namesProblem(names: string[]): string | undefined {
  const full = names.map((name, place) => name.trim() || usualName(place));
  const twice = full.find((name, place) => full.indexOf(name) !== place);
  return twice === undefined ? undefined : t`Two clusters are called ${twice}`;
}

/** The points of a silhouette as a shape: along the lower edge from the best row to the worst, and back on zero. */
export function silhouetteShape(values: Cluster["silhouettes"], low: number, high: number): string {
  const across = (value: number) => (((value - low) / (high - low)) * 100).toFixed(2);
  const step = 100 / Math.max(values.length, 1);
  const edge = values.flatMap((value, index) => [
    `${across(value)},${(index * step).toFixed(2)}`,
    `${across(value)},${((index + 1) * step).toFixed(2)}`,
  ]);
  return [`${across(0)},0`, ...edge, `${across(0)},100`].join(" ");
}
