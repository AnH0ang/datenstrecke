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

/** Changes a flow on a branch of its own so that the build of a dataset fails, and gives the run that failed. */
export async function branchFailed(
  request: APIRequestContext,
  name: string,
  target: string,
  before: string,
  after: string,
): Promise<string> {
  await branch(request, name);
  const path = "flows/features.yaml";
  const file = await request.get(`/api/v1/projects/${PROJECT}/files/${path}`, { params: { ref: name } });
  const { content, hash } = (await file.json()) as { content: string; hash: string };
  const files = [{ path, content: content.replace(before, after), base_hash: hash }];
  const commit = await post(request, `/projects/${PROJECT}/commits`, { branch: name, message: "Break it", files });
  expect(commit.status, JSON.stringify(commit.body)).toBeLessThan(300);
  await expect(build(request, name, [target])).rejects.toThrow();
  const runs = await request.get(`/api/v1/projects/${PROJECT}/runs`, { params: { env: name, status: "failed" } });
  return (await runs.json()).results[0].id as string;
}
