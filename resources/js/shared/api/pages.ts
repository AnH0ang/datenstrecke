/** The settings of an infinite query over a list with a cursor. */
export const cursorPages = {
  initialPageParam: "",
  getNextPageParam: ({ next_cursor }: { next_cursor: string | null }) => next_cursor ?? undefined,
};
