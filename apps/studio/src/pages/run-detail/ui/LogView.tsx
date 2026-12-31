import { t } from "@lingui/core/macro";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorText, logList } from "@/shared/api";

/** The log of one step. It asks for the text after a cursor every two seconds while the step runs. */
export function LogView({ run, node, live }: { run: string; node: string; live: boolean }) {
  const { project, query } = useEnvironment();
  const [text, setText] = useState("");
  const cursor = useRef(0);
  const box = useRef<HTMLPreElement>(null);
  const { error, isPending } = useQuery({
    queryKey: ["log", project, run, node, live],
    queryFn: async ({ signal }) => {
      const { data } = await logList({
        path: { project, run },
        query: { ...query, node, after: cursor.current },
        signal,
        throwOnError: true,
      });
      if (data.cursor !== cursor.current) {
        cursor.current = data.cursor;
        setText((before) => before + data.text);
      }
      return data.cursor;
    },
    refetchInterval: live ? 2000 : false,
    staleTime: 0,
    gcTime: 0,
  });
  useEffect(() => {
    // Follows the end, unless the reader has scrolled up.
    const element = box.current;
    if (element && element.scrollHeight - element.scrollTop - element.clientHeight < 80)
      element.scrollTop = element.scrollHeight;
  }, [text]);
  return (
    <pre
      ref={box}
      className="max-h-96 min-h-32 overflow-auto rounded-lg border bg-muted p-4 font-mono text-xs leading-5 whitespace-pre-wrap"
      tabIndex={0}
      aria-label={t`Log of ${node}`}
    >
      {error
        ? errorText(error)
        : text || (isPending || live ? t`Waiting for output…` : t`This step wrote nothing to its log.`)}
    </pre>
  );
}
