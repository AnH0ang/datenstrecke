import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { BookOpenTextIcon, FileTextIcon, PencilIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { ProjectMarkdown } from "@/entities/flow";
import { useFileSave } from "@/features/file-save";
import { fileGetOptions, fileListOptions } from "@/shared/api";
import { ActionButton, EmptyState, Loaded } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

/** The README of the branch. Hosts of git repositories show the same file. */
export function ReadmeCard() {
  const { project, env, path, branch, isMain, allowed } = useEnvironment();
  const list = useQuery(fileListOptions({ path, query: { ref: branch } }));
  const save = useFileSave();
  const file = list.data?.files.find((item) => /^readme\.md$/i.test(item.path))?.path ?? "";
  const text = useQuery({
    ...fileGetOptions({ path: { ...path, path: file }, query: { ref: branch } }),
    enabled: file !== "",
  });
  if (list.data && !file) {
    const start = `# ${project}\n\nSay what the project is for, and where to start.\n`;
    return (
      <EmptyState
        icon={BookOpenTextIcon}
        title={t`No README yet`}
        action={
          <ActionButton
            blocked={isMain ? t`main is read-only. Write it on a branch` : allowed("code:write")}
            disabled={save.isPending}
            onClick={() =>
              save.mutate({
                message: "Add a README",
                files: [{ path: "README.md", content: start, base_hash: null }],
              })
            }
          >
            <Trans>Start one</Trans>
          </ActionButton>
        }
      >
        <Trans>
          The file README.md of the project shows up here. Say in it what the project is for, and where to start.
        </Trans>
      </EmptyState>
    );
  }
  return (
    <Card className="min-w-0 gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle className="font-mono text-[0.9375rem]">{file || "README.md"}</CardTitle>
        <CardAction>
          <Button size="sm" variant="outline" asChild>
            <Link to="/projects/$project/files" params={{ project }} search={{ env, path: file }}>
              {isMain ? <FileTextIcon /> : <PencilIcon />} {isMain ? t`Open` : t`Edit`}
            </Link>
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="px-5">
        <Loaded query={text}>{({ content }) => <ProjectMarkdown page text={content} />}</Loaded>
      </CardContent>
    </Card>
  );
}
