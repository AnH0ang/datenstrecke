/** Where to go afterwards. Only an address of the Studio counts, so that a link cannot lead elsewhere. */
export const nextSearch = (search: Record<string, unknown>): { to?: string } =>
  typeof search.to === "string" && search.to.startsWith("/") && !search.to.startsWith("//") ? { to: search.to } : {};
