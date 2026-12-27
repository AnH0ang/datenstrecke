import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { useOverrides } from "@/entities/flow";
import { previewCreate } from "@/shared/api";
import { gridRead } from "@/shared/lib/arrow";

import { useStep } from "./step";

export type Found = { value: string; count: number };

/**
 * The most frequent values of a column before the step, from a sample. They are only suggestions, so an error is
 * no message, and a change further up does not ask again at once. An empty name asks nothing.
 */
export function useColumnValues(column: string, rows = 50): { values: Found[]; isFetching: boolean } {
  const { path, query, allowed } = useEnvironment();
  const { sample } = useStep();
  const overrides = useOverrides();
  const { data, isFetching } = useQuery({
    queryKey: ["values", path.project, query.env, sample.node, sample.ops, sample.key, sample.request, column, rows],
    queryFn: async ({ signal }) => {
      const body = { ...sample.request, node: sample.node, ops: sample.ops, column, rows, overrides };
      const { data: rowsFound } = await previewCreate({
        path,
        query,
        body,
        signal,
        parseAs: "blob",
        throwOnError: true,
      });
      return (await gridRead(rowsFound as Blob)).rows;
    },
    enabled: column !== "" && sample.node !== "" && !allowed("dataset:preview"),
    staleTime: 300_000,
    retry: false,
  });
  const values = (data ?? []).flatMap(([value, count]) =>
    value === null || value === undefined ? [] : [{ value: String(value), count: Number(count) }],
  );
  return { values, isFetching };
}
