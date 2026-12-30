import { useNavigate, useSearch } from "@tanstack/react-router";

/** What the address of the Flow page holds. */
export type FlowSearch = {
  flow?: string;
  node?: string;
  q?: string;
  /** The states that the search is narrowed down to, with commas between them. */
  state?: string;
  color?: string;
  tab?: string;
  yaml?: boolean;
};

export function useFlowSearch() {
  const search = useSearch({ from: "/_app/projects/$project/" });
  const navigate = useNavigate({ from: "/projects/$project/" });
  const set = (changes: { [K in keyof FlowSearch]?: FlowSearch[K] | undefined }, replace = true) =>
    void navigate({
      search: (before) =>
        Object.fromEntries(
          Object.entries({ ...before, ...changes }).filter(
            ([, value]) => value !== undefined && value !== "" && value !== false,
          ),
        ) as FlowSearch,
      replace,
    });
  return { search, set };
}
