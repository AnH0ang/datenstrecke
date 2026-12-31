import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { PresentationIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { EmptyState, ErrorState, Loading, Page } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import type { ReportSearch } from "../model/search";
import { useReport } from "../model/use-report";
import { ReportEditor } from "./ReportEditor";
import { ReportReader } from "./ReportReader";

export function ReportDetailPage() {
  const { report: name = "" } = useParams({ strict: false }) as { report?: string };
  const { env } = useEnvironment();
  return <Detail key={`${env}/${name}`} name={name} />;
}

function Detail({ name }: { name: string }) {
  const { project, env, branch, locked } = useEnvironment();
  const navigate = useNavigate();
  const search = useSearch({ strict: false }) as ReportSearch;
  const read = useReport(name, search.show ?? [], Boolean(search.full));
  const { list, found, file, report } = read;
  const editing = Boolean(search.edit) && !locked && report !== null && file.data !== undefined;
  const edit = (open: boolean) =>
    void navigate({
      to: ".",
      search: ({ edit: _, ...rest }: ReportSearch) => (open ? { ...rest, edit: true } : rest),
      replace: true,
      ignoreBlocker: true,
    });

  if (editing && found)
    // An error that comes later must not take the draft away, so nothing below is asked while somebody edits.
    return (
      <ReportEditor
        report={report}
        file={{ path: found.file, content: file.data.content, hash: file.data.hash }}
        answerOf={read.answerOf}
        oldOf={read.rowsOf}
        loading={read.numbers.isLoading}
        onClose={() => edit(false)}
      />
    );
  const error = list.error ?? file.error;
  if (error) return <ErrorState error={error} className="m-6 border" />;
  if (list.data && !found)
    return (
      <Page>
        <EmptyState
          icon={PresentationIcon}
          title={t`No report ${name} on ${branch}`}
          action={
            <Button variant="outline" asChild>
              <Link to="/projects/$project/reports" params={{ project }} search={{ env }}>
                <Trans>All reports</Trans>
              </Link>
            </Button>
          }
        />
      </Page>
    );
  if (!found || !file.data)
    return (
      <Page>
        <Loading />
      </Page>
    );
  return (
    <ReportReader
      found={found}
      file={file.data}
      read={read}
      choices={search.show ?? []}
      onChoose={(show) =>
        void navigate({
          to: ".",
          search: ({ show: _, ...rest }: ReportSearch) => (show.length ? { ...rest, show } : rest),
          replace: true,
        })
      }
      onEdit={() => edit(true)}
    />
  );
}
