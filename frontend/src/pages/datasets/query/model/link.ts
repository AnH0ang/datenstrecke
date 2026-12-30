import type { ChartSpec } from "@/widgets/chart-builder";

import { type QuerySearch, querySearchRead } from "./search";

/** Mail programs and chats cut off longer addresses. */
const MOST = 8_000;

/**
 * The address of the page with a query, or nothing when it would be too long. The query stands behind the #, which a
 * browser keeps to itself, so no log of a server holds it. A chat takes the letters of Base64 for a part of the
 * address, and not the closing bracket of `COUNT(*)`.
 */
export function queryLink(page: string, query: string, chart?: ChartSpec): string | null {
  const bytes = new TextEncoder().encode(JSON.stringify({ query, chart }));
  if (bytes.length > MOST) return null;
  const text = btoa(String.fromCharCode(...bytes));
  const link = `${page}#q=${text.replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "")}`;
  return link.length > MOST ? null : link;
}

/** What stands behind the # of such an address, or nothing when a part of it is missing. */
export function queryLinkRead(hash: string): QuerySearch | null {
  try {
    const text = atob(hash.replace(/^#?q=/, "").replaceAll("-", "+").replaceAll("_", "/"));
    const bytes = Uint8Array.from(text, (letter) => letter.charCodeAt(0));
    const { query, chart } = querySearchRead(JSON.parse(new TextDecoder().decode(bytes)) as Record<string, unknown>);
    return query ? { query, ...(chart ? { chart } : {}) } : null;
  } catch {
    return null;
  }
}
