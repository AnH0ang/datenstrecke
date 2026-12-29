import type { Page } from "@playwright/test";

type Chunk = { type: string } & Record<string, unknown>;

export const says = (text: string): Chunk[] => [
  { type: "text-start", id: "t" },
  { type: "text-delta", id: "t", delta: text },
  { type: "text-end", id: "t" },
];
export const calls = (toolName: string, input: unknown): Chunk[] => {
  const toolCallId = `${toolName}-${Math.random()}`;
  return [
    { type: "tool-input-start", toolCallId, toolName },
    { type: "tool-input-available", toolCallId, toolName, input },
  ];
};

/** Plays the assistant without a language model: one list of chunks for each step that the Studio asks for. */
export async function answersPlay(page: Page, steps: Chunk[][]) {
  const left = [...steps];
  await page.route("**/conversations/*/answers", (route) => {
    const chunks = [{ type: "start" }, { type: "start-step" }, ...(left.shift() ?? []), { type: "finish-step" }];
    const lines = [...chunks, { type: "finish" }].map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`);
    return route.fulfill({
      headers: { "Content-Type": "text/event-stream", "x-vercel-ai-ui-message-stream": "v1" },
      body: `${lines.join("")}data: [DONE]\n\n`,
    });
  });
}
