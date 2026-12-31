import { useQuery } from "@tanstack/react-query";

import { connectionSchemaGet } from "@/shared/api";

import type { Shapes } from "./draft";

/** The fields of every type of connection that the server knows. */
export function useShapes(): Shapes {
  const { data } = useQuery({
    queryKey: ["schema", "connection"],
    queryFn: async () => {
      const { data: schema } = await connectionSchemaGet({ throwOnError: true });
      const defs = Object.values((schema as { $defs: Shapes }).$defs);
      return Object.fromEntries(
        defs.map((shape) => [String((shape.properties.type as { const?: string }).const), shape]),
      ) as Shapes;
    },
    staleTime: Number.POSITIVE_INFINITY,
  });
  return data ?? {};
}
