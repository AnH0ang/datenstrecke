import { t } from "@lingui/core/macro";

/** The words that the API and the flow files use for states, actions and kinds. Everything else is a name. */
const WORDS: Record<string, string> = {
  // The states of runs, steps, notebooks and changes of the packages
  queued: t`queued`,
  running: t`running`,
  starting: t`starting`,
  stopped: t`stopped`,
  succeeded: t`succeeded`,
  cancelled: t`cancelled`,
  waiting: t`waiting`,
  built: t`built`,
  reused: t`reused`,
  kept: t`kept`,
  inlined: t`inlined`,
  skipped: t`skipped`,
  // What a build does with a step
  build: t`build`,
  reuse: t`reuse`,
  keep: t`keep`,
  inline: t`inline`,
  // Checks, approvals and the audit log
  passed: t`passed`,
  failed: t`failed`,
  approved: t`approved`,
  rejected: t`rejected`,
  expired: t`expired`,
  allowed: t`allowed`,
  denied: t`denied`,
  // What a branch changes
  added: t`added`,
  changed: t`changed`,
  removed: t`removed`,
  // Kinds of nodes
  dataset: t`dataset`,
  transform: t`transform`,
  table: t`table`,
  model: t`model`,
  evaluation: t`evaluation`,
  // What a list in a form holds
  column: t`column`,
  value: t`value`,
  parameter: t`parameter`,
  function: t`function`,
  country: t`country`,
  tag: t`tag`,
  // How long a place on the axis of a chart is
  hour: t`hour`,
  day: t`day`,
  week: t`week`,
  month: t`month`,
  quarter: t`quarter`,
  year: t`year`,
};

export const word = (name: string): string => WORDS[name] ?? name;
