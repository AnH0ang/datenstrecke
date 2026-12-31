import { t } from "@lingui/core/macro";

/** Looks at the text of a field and says what is wrong with it. */
export type Check = (field: { value: string }) => string | undefined;

/** The first problem that one of the checks finds. */
export const every =
  (...checks: Check[]): Check =>
  (field) => {
    for (const check of checks) {
      const problem = check(field);
      if (problem) return problem;
    }
    return undefined;
  };

export const required: Check = ({ value }) => (value ? undefined : t`This cannot be empty`);

// Like those of a browser, the checks below have nothing to say about an empty field.
const matching =
  (pattern: RegExp, problem: string): Check =>
  ({ value }) =>
    !value || pattern.test(value) ? undefined : problem;

/** The name of a node, a parameter or a trigger, which code can use as it is. */
export const identifier = matching(
  /^[a-z][a-z0-9_]*$/,
  t`Start with a lower-case letter, then use lower-case letters, digits and _`,
);

/** The name of a project, a connection, a channel or a pool, which is part of an address. */
export const key = matching(
  /^[a-z][a-z0-9_-]*$/,
  t`Start with a lower-case letter, then use lower-case letters, digits, - and _`,
);

/** The name of an organization, which is part of an address and of the names of its machines. */
export const organizationKey = matching(
  /^[a-z][a-z0-9-]*$/,
  t`Start with a lower-case letter, then use lower-case letters, digits and -`,
);

export const email = matching(/^[^\s@]+@[^\s@]+$/, t`Enter an e-mail address`);

export const url: Check = ({ value }) =>
  !value || URL.canParse(value) ? undefined : t`Enter a whole address, with https:// at its start`;

/** A whole number with a unit, as flow files write a time. */
export const duration = matching(/^[1-9]\d*[smhdw]$/, t`Enter a whole number and a unit, such as 26h or 7d`);

export const wholeNumber =
  (min: number): Check =>
  ({ value }) =>
    /^\d+$/.test(value) && Number(value) >= min ? undefined : t`Enter a whole number, ${min} or more`;
