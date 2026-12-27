import { type APIRequestContext, type APIResponse, expect, test } from "@playwright/test";

type Values = Record<string, string>;

/** The body of an answer. Any other answer than a success ends the test with what the server said. */
async function body(answer: APIResponse) {
  expect(answer.ok(), `${answer.url()}: ${answer.status()} ${await answer.text()}`).toBe(true);
  return answer.json();
}

export const get = async (request: APIRequestContext, path: string, params: Values = {}) =>
  body(await request.get(`/api/v1${path}`, { params }));

/** A POST as the Studio sends it: with the CSRF token of the session, and from the Studio's own address. */
export async function send(request: APIRequestContext, path: string, data: unknown = {}, params: Values = {}) {
  const { cookies } = await request.storageState();
  const token = cookies.find((cookie) => cookie.name === "csrftoken")?.value ?? "";
  const origin = new URL(test.info().project.use.baseURL ?? "").origin;
  return request.post(`/api/v1${path}`, {
    data,
    params,
    headers: { "X-CSRFToken": token, Origin: origin },
    timeout: 200_000,
  });
}

export const post = async (...args: Parameters<typeof send>) => body(await send(...args));

type Edit = { project: string; branch: string; path: string; message?: string; before: string; after: string };

/** Commits one file with `before` replaced by `after`. */
export async function edit(request: APIRequestContext, { project, branch, path, message, before, after }: Edit) {
  const { content, hash } = await get(request, `/projects/${project}/files/${path}`, { ref: branch });
  expect(content).toContain(before);
  const files = [{ path, content: content.replace(before, after), base_hash: hash }];
  await post(request, `/projects/${project}/commits`, { branch, message, files });
}

/** Builds an environment, waits for the end of the run and answers with it. */
export async function build(request: APIRequestContext, project: string, env: string, targets: string[] = []) {
  const { id } = await post(request, `/projects/${project}/build`, { targets }, { env });
  const run = () => get(request, `/projects/${project}/runs/${id}`, { env });
  await expect.poll(async () => (await run()).status, { timeout: 600_000 }).not.toMatch(/queued|running/);
  return run();
}
