import { type APIRequestContext, expect } from "@playwright/test";

/** One project for the whole run. The setup creates it and the teardown deletes it. */
export const PROJECT = "e2e-studio";

export async function post(
  request: APIRequestContext,
  path: string,
  data: unknown = {},
  query: Record<string, string> = {},
) {
  const { cookies } = await request.storageState();
  const token = cookies.find((cookie) => cookie.name === "csrftoken")?.value ?? "";
  const answer = await request.post(`/api/v1${path}`, {
    data,
    params: query,
    headers: { "X-CSRFToken": token, Referer: "https://localhost" },
    timeout: 200_000,
  });
  return { status: answer.status(), body: await answer.json().catch(() => null) };
}

/** A branch of its own for each test, so that they can run side by side. */
export async function branch(request: APIRequestContext, name: string) {
  const { status, body } = await post(request, `/projects/${PROJECT}/branches/create`, { name, start: "main" });
  expect(status, JSON.stringify(body)).toBeLessThan(300);
}

/** Builds datasets on a branch and waits until they are there. A failed build says so at once. */
export async function build(request: APIRequestContext, env: string, targets: string[]) {
  const { status, body } = await post(request, `/projects/${PROJECT}/build`, { targets }, { env });
  expect(status, JSON.stringify(body)).toBeLessThan(300);
  const state = async () => {
    const answer = await request.get(`/api/v1/projects/${PROJECT}/runs/${body.id}`, { params: { env } });
    return (await answer.json()).status as string;
  };
  await expect.poll(state, { timeout: 240_000 }).not.toMatch(/queued|running/);
  expect(await state()).toBe("succeeded");
}
