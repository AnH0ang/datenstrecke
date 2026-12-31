/** The settings of an infinite query over a list with a cursor. */
export const cursorPages = {
  initialPageParam: "",
  getNextPageParam: ({ next }: { next?: string | null }) =>
    next ? (new URL(next).searchParams.get("cursor") ?? undefined) : undefined,
};
