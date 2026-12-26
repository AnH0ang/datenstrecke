type Search = { to?: string | undefined; problem?: string | undefined };

/** An address that no browser finds. What still points to it after parsing stays in the Studio. */
const HERE = "http://studio.invalid";

/** Browsers read more than `//` as the start of another site, such as `/\`. So the address is parsed as they do it. */
const inside = (to: string) => to.startsWith("/") && URL.canParse(to, HERE) && new URL(to, HERE).origin === HERE;

/**
 * Where to go afterwards, and why the way through the provider failed.
 * The router keeps every value that is left out here as it came, so a refused one is overwritten.
 */
export const signInSearch = ({ to, problem }: Record<string, unknown>): Search => ({
  to: typeof to === "string" && inside(to) ? to : undefined,
  problem: typeof problem === "string" ? problem : undefined,
});
