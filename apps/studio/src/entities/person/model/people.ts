import { t } from "@lingui/core/macro";
import { useQuery } from "@tanstack/react-query";

import { type ColleagueListOutput, colleagueListOptions, sessionGetOptions } from "@/shared/api";
import type { Option } from "@/shared/kit";

export type Person = ColleagueListOutput["people"][number];

/** The people of a project to pick one from, with the reader first. `fits` says who could do what is asked. */
export function usePeople(project: string, fits: (person: Person) => boolean, enabled = true): Option[] {
  const { data } = useQuery({ ...colleagueListOptions({ path: { project } }), enabled, staleTime: 60_000 });
  const { data: session } = useQuery({ ...sessionGetOptions(), staleTime: 60_000 });
  const own = session?.user?.email;
  return (data?.people ?? [])
    .filter(fits)
    .toSorted((a, b) => Number(b.email === own) - Number(a.email === own) || a.name.localeCompare(b.name))
    .map((person) => ({
      value: person.id,
      label: person.name,
      hint: person.email === own ? t`You` : person.name === person.email ? "" : person.email,
    }));
}
