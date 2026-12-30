import { t } from "@lingui/core/macro";

/** These events go to these channels. */
export type Rule = { when: string[]; to: string[] };

type Event = { key: string; title: string; hint: string };

/** The events that a rule can name. */
export const EVENTS: Event[] = [
  { key: "run_failed", title: t`A run fails`, hint: t`Told once, also when the same build goes on failing` },
  { key: "run_recovered", title: t`A run succeeds again`, hint: t`The first one after a failure` },
  { key: "run_slow", title: t`A run is slow`, hint: t`It is still going after more than twice its usual time` },
  { key: "run_succeeded", title: t`A run succeeds`, hint: t`Every one of them` },
  { key: "check_failed", title: t`A check fails`, hint: t`One that blocks the build. Told once, like a failed run` },
  { key: "check_warned", title: t`A check warns`, hint: t`Told once, until the check passes` },
  { key: "approval_waiting", title: t`An approval waits`, hint: t`A snapshot needs somebody to decide about it` },
  { key: "trigger_missed", title: t`A trigger is late`, hint: t`It did not run ten minutes after it should have` },
  {
    key: "dataset_outdated",
    title: t`A dataset is too old`,
    hint: t`Older than its highest age. Told once, and once more when it is fresh`,
  },
];

/** The name of an event. One that this version does not know is shown as it is written. */
export const eventTitle = (key: string) => EVENTS.find((event) => event.key === key)?.title ?? key;

/** The rules of a manifest, which may write a single one without a list. */
export const rulesOf = (notify: unknown): Rule[] => {
  const rules = (Array.isArray(notify) ? notify : notify ? [notify] : []) as Partial<Rule>[];
  return rules.map(({ when, to }) => ({ when: when ?? [], to: to ?? [] }));
};

/** What the manifest holds for them. One rule stays without a list, so that a project keeps the form it has. */
export const notifyOf = (rules: Rule[]): Rule | Rule[] | undefined => (rules.length > 1 ? rules : rules[0]);

/** Puts an item into a list, or takes it out. */
export const flip = (list: string[], item: string, on: boolean) =>
  on ? [...list, item] : list.filter((other) => other !== item);
