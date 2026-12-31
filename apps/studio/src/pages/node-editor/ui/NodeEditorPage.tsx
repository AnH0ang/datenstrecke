import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { CheckIcon, LockIcon, WorkflowIcon } from "lucide-react";
import { useEffect, useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, isSingle, useFlowDocument } from "@/entities/flow";
import { BuildButton } from "@/features/build-start";
import { flowFileListOptions } from "@/shared/api";
import { EmptyState, Page, StatusBadge } from "@/shared/kit";
import { useCommands } from "@/shared/lib/commands";
import { Button } from "@datenstrecke/ui/components/button";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { HeaderActions } from "@/widgets/app-shell";

import { QueryBuilder } from "./QueryBuilder";
import { SingleEditor } from "./SingleEditor";
import { TextEditor } from "./TextEditor";

/** The full editor of a query, an sql transform or a single op, and of a python one with code of its own. It keeps the header, so one step back returns to the same one. */
export function NodeEditorPage() {
  const { node: name = "" } = useParams({ strict: false }) as { node?: string };
  const { project, env, branch, path, locked } = useEnvironment();
  const { key, files, past, future, open, undo, redo } = useFlowDocument();
  const wanted = `${project}@${branch}`;
  const { data } = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), enabled: key !== wanted });
  useEffect(() => {
    if (data && useFlowDocument.getState().key !== wanted) open(wanted, data.commit, data.files);
  }, [data, wanted, open]);
  const node = useMemo(() => graphDerive(files).byName[name], [files, name]);
  useCommands([
    {
      id: "flow:undo",
      title: t`Undo`,
      group: "Page",
      shortcut: "mod+z",
      run: undo,
      disabled: past.length ? undefined : t`Nothing to undo`,
    },
    {
      id: "flow:redo",
      title: t`Redo`,
      group: "Page",
      shortcut: "mod+shift+z",
      run: redo,
      disabled: future.length ? undefined : t`Nothing to redo`,
    },
  ]);
  if (key !== wanted) return <Skeleton className="m-4 h-96" />;
  const back = { to: "/projects/$project", params: { project }, search: { env, node: name } } as const;
  const text = node?.type === "sql" || (node?.type === "python" && node.value.code !== undefined);
  if (!node || node.role !== "transform" || (node.type !== "query" && !text && !isSingle(node.type))) {
    return (
      <Page>
        <EmptyState
          icon={WorkflowIcon}
          title={node ? t`${name} has no full editor` : t`No transform ${name} on ${branch}`}
          action={
            <Button asChild variant="outline">
              <Link {...back}>
                <Trans>Back to the flow</Trans>
              </Link>
            </Button>
          }
        />
      </Page>
    );
  }
  return (
    <>
      <HeaderActions>
        {locked && (
          <StatusBadge tone="neutral">
            <LockIcon className="size-3" /> <Trans>Read-only</Trans>
          </StatusBadge>
        )}
        <BuildButton targets={[name]} size="sm" variant="outline" />
        <Button size="sm" asChild>
          <Link {...back}>
            <CheckIcon /> <Trans>Done</Trans>
          </Link>
        </Button>
      </HeaderActions>
      {node.type === "query" ? (
        <QueryBuilder key={node.name} node={node} locked={locked} />
      ) : isSingle(node.type) ? (
        <SingleEditor key={node.name} node={node} locked={locked} />
      ) : (
        <TextEditor key={node.name} node={node} locked={locked} />
      )}
    </>
  );
}
