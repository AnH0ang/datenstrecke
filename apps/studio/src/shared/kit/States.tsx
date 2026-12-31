import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { type LucideIcon, TriangleAlertIcon } from "lucide-react";
import type { ReactNode } from "react";

import { errorText } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@datenstrecke/ui/components/empty";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";

type EmptyProps = { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode; className?: string };

/** Says what a page is for and offers the one next action. */
export const EmptyState = ({ icon: Icon, title, children, action, className }: EmptyProps) => (
  <Empty className={className ?? "border"}>
    <EmptyHeader>
      <EmptyMedia variant="icon">
        <Icon />
      </EmptyMedia>
      <EmptyTitle>{title}</EmptyTitle>
      {children && <EmptyDescription>{children}</EmptyDescription>}
    </EmptyHeader>
    {action && <EmptyContent>{action}</EmptyContent>}
  </Empty>
);

export const ErrorState = ({ error, retry, className }: { error: unknown; retry?: () => void; className?: string }) => (
  <EmptyState
    icon={TriangleAlertIcon}
    title={t`This could not be loaded`}
    className={className ?? "border"}
    action={
      retry && (
        <Button variant="outline" onClick={retry}>
          <Trans>Try again</Trans>
        </Button>
      )
    }
  >
    {errorText(error)}
  </EmptyState>
);

export const Loading = ({ rows = 6 }: { rows?: number }) => (
  <div className="space-y-3" aria-busy="true" aria-label={t`Loading`}>
    {Array.from({ length: rows }, (_, index) => (
      <Skeleton key={index} className="h-11 w-full" />
    ))}
  </div>
);

type Query<T> = { data: T | undefined; error: unknown; refetch: () => unknown };

/** Loading, failed or there. Stale data stays on screen while it is fetched again. */
export function Loaded<T>({
  query,
  children,
  rows,
}: {
  query: Query<T>;
  children: (data: T) => ReactNode;
  rows?: number;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error) return <ErrorState error={query.error} retry={() => void query.refetch()} />;
  return <Loading {...(rows ? { rows } : {})} />;
}
