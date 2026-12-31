import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  CircleAlertIcon,
  CircleXIcon,
  GitPullRequestArrowIcon,
  InboxIcon,
  MessageSquareWarningIcon,
} from "lucide-react";
import { useState } from "react";

import { ApprovalCard } from "@/features/approval-decide";
import { type InboxItem, inboxListOptions } from "@/shared/api";
import { Ago, EmptyState, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemGroup,
  ItemMedia,
  ItemTitle,
} from "@datenstrecke/ui/components/item";
import { Button } from "@datenstrecke/ui/components/button";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

const RunLink = ({ item, label }: { item: InboxItem; label: string }) => (
  <Button size="sm" variant="outline" asChild>
    <Link
      to="/projects/$project/runs/$run"
      params={{ project: item.project, run: item.run ?? "" }}
      search={{ env: item.environment }}
    >
      {label}
    </Link>
  </Button>
);

/** A branch to look at, or an own one that somebody wants changed. */
function ReviewItem({ item }: { item: InboxItem }) {
  const changes = item.kind === "changes";
  return (
    <Item variant="outline">
      <ItemMedia>
        {changes ? (
          <MessageSquareWarningIcon className="size-5 text-warning-ink" />
        ) : (
          <GitPullRequestArrowIcon className="size-5 text-info-ink" />
        )}
      </ItemMedia>
      <ItemContent>
        <ItemTitle>
          <span className="font-mono text-[0.8125rem]">{item.project}</span>
          {changes
            ? t`${item.person} wants changes on ${item.environment}`
            : t`${item.person} asks you to review ${item.environment}`}
        </ItemTitle>
        <ItemDescription className="whitespace-pre-wrap">
          {item.text && `${item.text} · `}
          <Ago at={item.created_at} />
        </ItemDescription>
      </ItemContent>
      <ItemActions>
        <Button size="sm" variant="outline" asChild>
          <Link to="/projects/$project/changes" params={{ project: item.project }} search={{ env: item.environment }}>
            {changes ? t`Open the branch` : t`Look at it`}
          </Link>
        </Button>
      </ItemActions>
    </Item>
  );
}

const GROUPS: Record<InboxItem["kind"], string> = {
  approval: "approval",
  review: "review",
  changes: "review",
  run: "failed",
  check: "failed",
};

export function InboxPage() {
  const inbox = useQuery({ ...inboxListOptions(), refetchInterval: 10_000 });
  const [kind, setKind] = useState("all");
  return (
    <Page>
      <PageHeader
        title={t`Inbox`}
        description={t`Approvals and reviews that wait for you, and what is broken in prod.`}
      />
      <Loaded query={inbox}>
        {({ items }) => {
          const shown = items.filter(
            (item) => kind === "all" || (kind === "mine" ? item.mine : GROUPS[item.kind] === kind),
          );
          if (!items.length) {
            return (
              <EmptyState icon={InboxIcon} title={t`Nothing needs you`}>
                <Trans>Approvals, reviews and failed runs of prod show up here.</Trans>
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
                <ToggleGroupItem value="mine">
                  <Trans>For me</Trans>
                </ToggleGroupItem>
                <ToggleGroupItem value="review">
                  <Trans>Reviews</Trans>
                </ToggleGroupItem>
                <ToggleGroupItem value="approval">
                  <Trans>Approvals</Trans>
                </ToggleGroupItem>
                <ToggleGroupItem value="failed">
                  <Trans>Failures</Trans>
                </ToggleGroupItem>
              </ToggleGroup>
              {!shown.length && (
                <p className="text-sm text-muted-foreground">
                  <Trans>Nothing of this kind.</Trans>
                </p>
              )}
              <ItemGroup className="gap-4">
                {shown.map((item) =>
                  GROUPS[item.kind] === "review" ? (
                    <ReviewItem key={`${item.project}-${item.environment}-${item.kind}-${item.person}`} item={item} />
                  ) : item.kind === "approval" ? (
                    <ApprovalCard
                      key={`${item.run}-${item.node}`}
                      project={item.project}
                      env={item.environment}
                      run={item.run ?? ""}
                      node={item.node}
                      blocked={item.can_decide ? undefined : item.refusal || t`Missing scope run:approve`}
                      description={
                        <Trans>
                          In <Name>{item.project}</Name>, environment <Name>{item.environment}</Name>, since{" "}
                          <Ago at={item.created_at} />.{" "}
                          <Link
                            to="/projects/$project/runs/$run"
                            params={{ project: item.project, run: item.run ?? "" }}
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
                        {item.assignee && (
                          <p className="text-sm">
                            {item.mine ? t`You look after it` : t`${item.assignee} looks after it`}
                          </p>
                        )}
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
