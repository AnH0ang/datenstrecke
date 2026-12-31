import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { lazy, Suspense, useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import { codeSet, type FlowNode, nodeSet, useCheck, useFlowDocument } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";

import { monacoTexts } from "../model/texts";

const CodeEditor = lazy(() => monacoTexts().then(() => import("./CodeEditor")));

/** The line of the code that an error of the check is about, as in `code.4`. */
const lineOf = (field: string) => Number(/^code\.(\d+)$/.exec(field)?.[1] ?? 0);

type Props = {
  node: FlowNode;
  /** Why the text cannot be changed. Code takes a scope of its own, which this adds. */
  locked: string | undefined;
  onRun?: () => void;
  wrap?: boolean;
  className?: string;
};

/** The text that a transform is made of: the statement of an sql transform, or the code of a python one. */
export function SourceEditor({ node, locked, onRun, wrap = false, className }: Props) {
  const { allowed } = useEnvironment();
  const edit = useFlowDocument((state) => state.edit);
  const { data } = useCheck();
  const python = node.type === "python";
  const field = python ? "code" : "query";
  const lock = locked ?? (python ? allowed("code:write") : undefined);
  const errors = useMemo(() => (data?.diagnostics ?? []).filter((item) => item.node === node.name), [data, node.name]);
  const markers = useMemo(
    () =>
      errors.flatMap((item) => {
        const line = lineOf(item.field);
        return line ? [{ line, message: item.message, severity: item.severity }] : [];
      }),
    [errors],
  );
  return (
    <div className={cn("flex h-full min-h-0 flex-col", className)}>
      <Suspense fallback={<Skeleton className="m-4 h-32" />}>
        <CodeEditor
          path={python ? "code.py" : "query.sql"}
          value={textOf(node.value[field])}
          readOnly={Boolean(lock)}
          markers={markers}
          onChange={(text) =>
            edit(
              (files) => (python ? codeSet(files, node.name, text) : nodeSet(files, node.name, [field], text)),
              `${field}.${node.name}`,
            )
          }
          {...(onRun ? { onRun } : {})}
          wrap={wrap}
          className="flex-1"
        />
      </Suspense>
      {lock && !locked && <p className="shrink-0 border-t px-4 py-2 text-sm text-muted-foreground">{lock}</p>}
      {errors.map((item) => (
        <p
          key={`${item.field} ${item.message}`}
          className={cn(
            "shrink-0 border-t px-4 py-2 text-sm",
            item.severity === "error" ? "text-destructive-ink" : "text-warning-ink",
          )}
          role="alert"
        >
          {lineOf(item.field) > 0 && (
            <span className="font-bold">
              <Trans>Line {lineOf(item.field)}:</Trans>{" "}
            </span>
          )}
          {item.message}
        </p>
      ))}
    </div>
  );
}
