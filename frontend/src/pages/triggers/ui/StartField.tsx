import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { CalendarClockIcon, FileClockIcon, ListEndIcon, WebhookIcon } from "lucide-react";

import type { Start } from "../model/draft";

const STARTS = [
  { key: "cron", icon: CalendarClockIcon, title: t`On a schedule`, hint: t`At certain times, such as every Monday` },
  { key: "watch", icon: FileClockIcon, title: t`On new data`, hint: t`When a file, a table or a query result changes` },
  { key: "after", icon: ListEndIcon, title: t`After a trigger`, hint: t`When a run of another one has succeeded` },
  { key: "webhook", icon: WebhookIcon, title: t`On a call`, hint: t`When a program calls the address of the trigger` },
] as const;

/** What makes a trigger start. Every choice says what it means, before anybody takes it. */
export const StartField = ({ value, onChange }: { value: Start; onChange: (start: Start) => void }) => (
  <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t`Starts`}>
    {STARTS.map(({ key, icon: Icon, title, hint }) => (
      <button
        key={key}
        type="button"
        role="radio"
        aria-checked={value === key}
        onClick={() => onChange(key)}
        className={cn(
          "flex flex-col items-start gap-1 rounded-lg border p-3 text-left text-sm",
          value === key ? "on-main shadow-sm" : "bg-card hover:bg-accent",
        )}
      >
        <Icon className="size-4 text-muted-foreground" />
        <span className="block font-bold">{title}</span>
        <span className="block text-xs text-muted-foreground">{hint}</span>
      </button>
    ))}
  </div>
);
