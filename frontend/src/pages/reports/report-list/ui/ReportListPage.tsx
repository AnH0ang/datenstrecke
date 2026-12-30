import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronRightIcon, PlusIcon, PresentationIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { reportListOptions } from "@/shared/api";
import { ActionButton, EmptyState, Loaded, MarkdownLine, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Button } from "@/shared/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/shared/ui/item";

import { NewReport } from "./NewReport";

/** The pages that people read who don't build flows. */
export function ReportListPage() {
  const { project, env, path, branch, isMain, locked } = useEnvironment();
  const reports = useQuery(reportListOptions({ path, query: { ref: branch } }));
  const [creating, setCreating] = useState(false);
  const add = (
    <ActionButton blocked={locked} onClick={() => setCreating(true)}>
      <PlusIcon /> New report
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Reports"
        description={
          <>
            Charts, tables and texts to read, with the data of <Name>{env}</Name>. Each one is a file of the project.
          </>
        }
        actions={add}
      />
      <Loaded query={reports}>
        {({ reports: all }) =>
          all.length ? (
            <div className="grid gap-4">
              {all.map((report) => (
                <Item key={report.name} variant="outline" asChild>
                  <Link
                    to="/projects/$project/reports/$report"
                    params={{ project, report: report.name }}
                    search={{ env }}
                  >
                    <ItemMedia variant="icon">
                      <PresentationIcon />
                    </ItemMedia>
                    <ItemContent>
                      <ItemTitle>{report.title}</ItemTitle>
                      {report.description && (
                        <ItemDescription>
                          <MarkdownLine text={report.description} />
                        </ItemDescription>
                      )}
                    </ItemContent>
                    <ItemActions>
                      {report.problem && <StatusBadge tone="destructive">Has an error</StatusBadge>}
                      <span className="text-xs whitespace-nowrap text-muted-foreground">
                        {plural(report.items, "item")}
                      </span>
                      <ChevronRightIcon className="size-4 text-muted-foreground" />
                    </ItemActions>
                  </Link>
                </Item>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={PresentationIcon}
              title={isMain ? "No reports are published yet" : `No reports on ${branch}`}
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Button variant="outline" asChild>
                    <Link to="/projects/$project/datasets" params={{ project }} search={{ env }}>
                      Draw a chart of a dataset
                    </Link>
                  </Button>
                  <Button variant="outline" asChild>
                    <Link to="/projects/$project/query" params={{ project }} search={{ env }}>
                      Write a query
                    </Link>
                  </Button>
                </div>
              }
            >
              A report keeps what is worth looking at again, for people who don't build flows. Start with an empty one,
              or draw a chart or run a query, and click <strong>Add to report</strong> above it.
            </EmptyState>
          )
        }
      </Loaded>
      <NewReport open={creating} onOpenChange={setCreating} taken={reports.data?.reports ?? []} />
    </Page>
  );
}
