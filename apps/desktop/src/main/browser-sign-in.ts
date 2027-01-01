import { createHash, randomBytes } from "node:crypto";

/** What the app needs to end a sign-in: where, with which code and secret, and which page opens then. */
export type Ticket = { server: string; to: string; code: string; verifier: string };

const secret = () => randomBytes(32).toString("base64url");

/**
 * A sign-in in the browser of the computer, as RFC 8252 wants it for apps. Any website can open the links of the app, so
 * only one that answers the last question counts. And any program can claim these links, so the code in them is worth
 * nothing without the secret, which never leaves the app before.
 */
export class BrowserSignIn {
  #asked: { server: string; to: string; state: string; verifier: string } | null = null;

  /** The page that the browser has to open. */
  begin(server: string, to: string): string {
    const verifier = secret();
    this.#asked = { server, to, state: secret(), verifier };
    const challenge = createHash("sha256").update(verifier).digest("base64url");
    return `${server}/desktop-sign-in?${new URLSearchParams({ challenge, state: this.#asked.state })}`;
  }

  /** What a link that came back is good for. A wrong one does not end the sign-in that somebody is waiting for. */
  take(link: string): Ticket | null {
    if (!URL.canParse(link) || !this.#asked) return null;
    const { protocol, host, searchParams } = new URL(link);
    const code = searchParams.get("code");
    if (protocol !== "datenstrecke:" || host !== "sign-in" || !code) return null;
    if (searchParams.get("state") !== this.#asked.state) return null;
    const { server, to, verifier } = this.#asked;
    this.#asked = null;
    return { server, to, code, verifier };
  }
}
