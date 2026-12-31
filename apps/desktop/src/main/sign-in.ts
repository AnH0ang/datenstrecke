import type { Session } from "electron";

type Account = { address: string; email: string; password: string };

/** Sign in like the page of the Studio does, unless the cookies of the last time still count. */
export async function signIn(session: Session, { address, email, password }: Account): Promise<boolean> {
  const answer = await session.fetch(`${address}/api/v1/session`);
  if (((await answer.json()) as { user: unknown }).user) return true;
  // The page sets the cookie against forged requests.
  await session.fetch(`${address}/sign-in`);
  const [token] = await session.cookies.get({ url: address, name: "csrftoken" });
  const signedIn = await session.fetch(`${address}/api/v1/session/create`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": token?.value ?? "" },
    body: JSON.stringify({ email, password }),
  });
  return signedIn.ok;
}
