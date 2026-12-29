import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleAlertIcon, CircleXIcon, InboxIcon } from "lucide-react";
import { useState } from "react";

import { ApprovalCard } from "@/features/approval-decide";
import { type InboxItem, inboxListOptions } from "@/shared/api";
import { Ago, EmptyState, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemMedia, ItemTitle } from "@/shared/ui/item";
import { Button } from "@/shared/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

const RunLink = ({ item, label }: { item: InboxItem; label: string }) => (
  <Button size="sm" variant="outline" asChild>
    <Link
      to="/projects/$project/runs/$run"
      params={{ project: item.project, run: item.run }}
      search={{ env: item.environment }}
    >
      {label}
    </Link>
  </Button>
);

export function InboxPage() {
  const inbox = useQuery({ ...inboxListOptions(), refetchInterval: 10_000 });
  const [kind, setKind] = useState("all");
  return (
    <Page>
      <PageHeader title={t`Inbox`} description={t`Approvals that wait for you, and what is broken in prod.`} />
      <Loaded query={inbox}>
        {({ items }) => {
          const shown = items.filter((item) => kind === "all" || (kind === "approval") === (item.kind === "approval"));
          if (!items.length) {
            return (
              <EmptyState icon={InboxIcon} title={t`Nothing needs you`}>
                <Trans>Approvals and failed runs of prod show up here.</Trans>
              </EmptyState>
            );
          }
          return (
            <>
              <ToggleGroup
                type="single"
                variant="outline"
                value={kind}
                onValueChange={(value) => value && setKind(value)}
              >
                <ToggleGroupItem value="all">
                  <Trans>All</Trans>
                </ToggleGroupItem>
                <ToggleGroupItem value="approval">
                  <Trans>Approvals</Trans>
                </ToggleGroupItem>
                <ToggleGroupItem value="failed">
                  <Trans>Failures</Trans>
                </ToggleGroupItem>
              </ToggleGroup>
              <ItemGroup className="gap-4">
                {shown.map((item) =>
                  item.kind === "approval" ? (
                    <ApprovalCard
                      key={`${item.run}-${item.node}`}
                      project={item.project}
                      env={item.environment}
                      run={item.run}
                      node={item.node}
                      blocked={
                        item.can_decide
                          ? undefined
                          : item.needs_other
                            ? t`A person who did not start the run has to decide`
                            : t`Missing scope run:approve`
                      }
                      description={
                        <Trans>
                          In <Name>{item.project}</Name>, environment <Name>{item.environment}</Name>, since{" "}
                          <Ago at={item.created_at} />.{" "}
                          <Link
                            to="/projects/$project/runs/$run"
                            params={{ project: item.project, run: item.run }}
                            search={{ env: item.environment }}
                            className="text-info-ink hover:underline"
                          >
                            Open the run
                          </Link>
                        </Trans>
                      }
                    />
                  ) : (
                    <Item key={`${item.run}-${item.kind}`} variant="outline">
                      <ItemMedia>
                        {item.kind === "check" ? (
                          <CircleAlertIcon className="size-5 text-destructive-ink" />
                        ) : (
                          <CircleXIcon className="size-5 text-destructive-ink" />
                        )}
                      </ItemMedia>
                      <ItemContent>
                        <ItemTitle>
                          <span className="font-mono text-[0.8125rem]">{item.project}</span>
                          {item.kind === "check" ? t`A check failed in prod` : t`The last run failed in prod`}
                        </ItemTitle>
                        <ItemDescription>
                          {item.text} · <Ago at={item.created_at} />
                        </ItemDescription>
                      </ItemContent>
                      <ItemActions>
                        <RunLink item={item} label={t`Open run`} />
                      </ItemActions>
                    </Item>
                  ),
                )}
              </ItemGroup>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
