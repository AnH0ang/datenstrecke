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
