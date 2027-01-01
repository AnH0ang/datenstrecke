/** Names of this computer. What is sent there crosses no network, so it needs no encryption. */
const LOCAL = /^(localhost|.+\.localhost|127(\.\d+){3}|\[::1\])$/;

/**
 * The server behind what somebody has typed or pasted, which can be the address of any page of the Studio. Without
 * `https://` in front, it is meant.
 */
export function addressRead(text: string): { server: string } | { problem: "invalid" | "insecure" } {
  const typed = text.trim();
  const complete = /^[a-z][a-z\d+.-]*:\/\//i.test(typed);
  if (!URL.canParse(complete ? typed : `https://${typed}`)) return { problem: "invalid" };
  const url = new URL(complete ? typed : `https://${typed}`);
  const local = LOCAL.test(url.hostname);
  if (!complete && local) url.protocol = "http:";
  if (url.protocol !== "https:" && url.protocol !== "http:") return { problem: "invalid" };
  if (url.protocol === "http:" && !local) return { problem: "insecure" };
  return { server: url.origin };
}
