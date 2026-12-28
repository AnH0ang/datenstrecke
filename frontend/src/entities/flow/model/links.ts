import { isFlow } from "./graph";

/** Where a link in a text of the project leads. */
export type Target =
  | { kind: "flow"; flow: string }
  /** A dataset or a transform. */
  | { kind: "node"; name: string }
  | { kind: "file"; path: string };

/**
 * Reads a relative link, as a git host shows it as well: `flows/model.yaml` is a flow, `flows/model.yaml#scores` a node
 * in it, and anything else a file of the repository. A link out of the repository leads nowhere.
 */
export function linkRead(href: string): Target | null {
  const [address = "", name = ""] = href.split("#");
  let path: string;
  try {
    path = decodeURIComponent(address).replace(/^(\.?\/)+/, "");
  } catch {
    return null;
  }
  if (!path || path.split("/").includes("..")) return null;
  if (!isFlow(path)) return { kind: "file", path };
  return name ? { kind: "node", name } : { kind: "flow", flow: path };
}
