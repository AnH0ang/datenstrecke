import { useQuery } from "@tanstack/react-query";
import { Suspense } from "react";

import { useEnvironment } from "@/entities/environment";
import { type FlowNode, useFlowDocument, useOverrides } from "@/entities/flow";
import { codeGet, errorText } from "@/shared/api";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { CodeEditor } from "@/widgets/code-editor";

/** The entry of a transform in its file. */
export function NodeText({ node }: { node: FlowNode }) {
  const text = useFlowDocument((state) => state.files[node.file] ?? "");
  const line = text.split("\n").findIndex((item) => item.startsWith(`  ${node.name}:`)) + 1;
  return (
    <Suspense fallback={<Skeleton className="m-4 h-32" />}>
      <CodeEditor path={node.file} value={text} readOnly line={line} />
    </Suspense>
  );
}

/** A transform as Polars code. */
export function NodeCode({ name }: { name: string }) {
  const { path, query } = useEnvironment();
  const overrides = useOverrides();
  const { data, error } = useQuery({
    queryKey: ["code", path.project, query.env, name, overrides],
    queryFn: async () =>
      (await codeGet({ path, query, body: { node: name, overrides }, throwOnError: true })).data.code,
    retry: false,
  });
  if (error) return <p className="p-4 text-sm text-muted-foreground">{errorText(error)}</p>;
  return (
    <Suspense fallback={<Skeleton className="m-4 h-32" />}>
      <CodeEditor path="step.py" value={data ?? ""} readOnly />
    </Suspense>
  );
}
