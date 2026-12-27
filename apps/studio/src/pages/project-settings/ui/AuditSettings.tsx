import { Button } from "@datenstrecke/ui/components/button";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { useInfiniteQuery } from "@tanstack/react-query";
import { DownloadIcon, SearchIcon } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { auditListInfiniteOptions, cursorPages } from "@/shared/api";
import { ActionButton, ErrorState, Loaded, Page, PageHeader } from "@/shared/kit";
import { AuditTable } from "@/widgets/audit-table";

export function AuditSettings() {
  const { path, project, allowed } = useEnvironment();
  const [search, setSearch] = useState("");
  const wanted = useDeferredValue(search);
  const blocked = allowed("audit:read");
  const log = useInfiniteQuery({
    ...auditListInfiniteOptions({ path, query: wanted ? { search: wanted } : {} }),
    ...cursorPages,
    select: ({ pages }) => pages.flatMap((page) => page.results),
    enabled: !blocked,
  });
  return (
    <Page>
      <PageHeader
        title="Audit log"
        description="Every change, every preview and export, every approval and every pointer that moved. Entries are never changed."
        actions={
          <ActionButton variant="outline" blocked={blocked} asChild={!blocked}>
            {blocked ? (
              "Export"
            ) : (
              <a href={`/api/v1/projects/${project}/audit/export`} download>
                <DownloadIcon /> Export as JSON lines
              </a>
            )}
          </ActionButton>
        }
      />
      {blocked ? (
        <ErrorState error={new Error(blocked)} />
      ) : (
        <>
          <InputGroup className="max-w-sm">
            <InputGroupAddon>
              <SearchIcon />
            </InputGroupAddon>
            <InputGroupInput
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Person, operation or target"
              aria-label="Search the log"
            />
          </InputGroup>
          <Loaded query={log}>{(entries) => <AuditTable entries={entries} />}</Loaded>
          {log.hasNextPage && (
            <Button
              variant="outline"
              className="self-center"
              disabled={log.isFetchingNextPage}
              onClick={() => void log.fetchNextPage()}
            >
              Show older entries
            </Button>
          )}
        </>
      )}
    </Page>
  );
}
