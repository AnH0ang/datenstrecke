import type { Problem } from "../shared/connect.ts";

type Trouble = Omit<Problem, "address">;
type Ask = (url: string, init: RequestInit) => Promise<Response>;

/** Ask a server who it is. Nothing means that it is a datenstrecke, and that it is ready. */
export async function serverCheck(server: string, ask: Ask): Promise<Trouble | null> {
  let answer: Response;
  try {
    answer = await ask(`${server}/api/v1/session`, {
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.timeout(10_000),
    });
  } catch (error) {
    return networkTrouble(error instanceof Error ? error.message : String(error));
  }
  if (answer.status >= 500) return { kind: "failing", detail: `HTTP ${answer.status}` };
  // Any website answers something. Only ours says how people sign in there.
  const session = (await answer.json().catch(() => null)) as Record<string, unknown> | null;
  const ours = typeof session?.["password_sign_in"] === "boolean" && Array.isArray(session["providers"]);
  return ours ? null : { kind: "foreign", detail: "" };
}

/** What an error of Chromium means, such as `net::ERR_CERT_DATE_INVALID`. */
export function networkTrouble(message: string): Trouble {
  const detail = message.replace("net::", "");
  if (/redirect/i.test(message)) return { kind: "redirected", detail: "" };
  return { kind: message.includes("ERR_CERT_") ? "certificate" : "unreachable", detail };
}
