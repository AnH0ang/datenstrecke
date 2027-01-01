import type { Problem } from "../shared/connect.ts";

type Trouble = Omit<Problem, "address">;
type Ask = (url: string, init: RequestInit) => Promise<Response>;

/** What the app has to know about a server before it opens a window for it. */
export type Checked = {
  trouble: Trouble | null;
  /** Whether its Studio draws the bar at the top of a window. An older one does not know how. */
  titleBar: boolean;
};

const failed = (trouble: Trouble): Checked => ({ trouble, titleBar: false });

/** Ask a server who it is, and whether it is ready. */
export async function serverCheck(server: string, ask: Ask): Promise<Checked> {
  let answer: Response;
  try {
    answer = await ask(`${server}/api/v1/session`, {
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.timeout(10_000),
    });
  } catch (error) {
    return failed(networkTrouble(error instanceof Error ? error.message : String(error)));
  }
  if (answer.status >= 500) return failed({ kind: "failing", detail: `HTTP ${answer.status}` });
  // Any website answers something. Only ours says how people sign in there.
  const session = (await answer.json().catch(() => null)) as Record<string, unknown> | null;
  const ours = typeof session?.["password_sign_in"] === "boolean" && Array.isArray(session["providers"]);
  return ours ? { trouble: null, titleBar: session["title_bar"] === true } : failed({ kind: "foreign", detail: "" });
}

/** What an error of Chromium means, such as `net::ERR_CERT_DATE_INVALID`. */
export function networkTrouble(message: string): Trouble {
  const detail = message.replace("net::", "");
  if (/redirect/i.test(message)) return { kind: "redirected", detail: "" };
  return { kind: message.includes("ERR_CERT_") ? "certificate" : "unreachable", detail };
}
