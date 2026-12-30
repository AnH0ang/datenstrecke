import { count } from "@/shared/lib/format";

import { type Usage, usageText } from "../model/messages";

/** What the model said that it took: one answer, and below the newest one also the whole chat. */
export function Tokens({ usage, whole }: { usage: Usage; whole?: Usage | undefined }) {
  const text = usageText(usage);
  if (!text) return null;
  return (
    <p
      className="text-xs text-muted-foreground tabular-nums first-letter:uppercase"
      title={usage.cached ? `${count(usage.cached)} of the tokens in came from the cache of the model` : undefined}
    >
      {text}
      {whole && <>. This chat: {usageText(whole)}</>}
    </p>
  );
}
