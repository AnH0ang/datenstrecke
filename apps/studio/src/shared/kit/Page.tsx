import { cn } from "cn";
import type { ReactNode } from "react";

export const Page = ({ children, className }: { children: ReactNode; className?: string }) => (
  <div className={cn("mx-auto flex w-full max-w-6xl flex-col gap-6 p-6", className)}>{children}</div>
);

type HeaderProps = { title: ReactNode; description?: ReactNode; actions?: ReactNode; badges?: ReactNode };

export const PageHeader = ({ title, description, actions, badges }: HeaderProps) => (
  <div className="flex flex-wrap items-start justify-between gap-4">
    <div className="min-w-0 space-y-1">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="truncate text-2xl font-extrabold tracking-tight">{title}</h1>
        {badges}
      </div>
      {description && <div className="max-w-2xl text-sm text-muted-foreground">{description}</div>}
    </div>
    {actions && <div className="flex max-w-full flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

/** Name and value pairs in a side column. */
export const Facts = ({ items }: { items: Record<string, ReactNode> }) => (
  <dl className="grid grid-cols-1 gap-3 text-sm">
    {Object.entries(items).map(([name, value]) => (
      <div key={name} className="flex items-baseline justify-between gap-4">
        <dt className="shrink-0 text-muted-foreground">{name}</dt>
        <dd className="min-w-0 truncate text-right">{value}</dd>
      </div>
    ))}
  </dl>
);
