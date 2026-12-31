import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";
import { cn } from "cn";
import { ArrowRightIcon, CircleCheckIcon, FolderPlusIcon, type LucideIcon } from "lucide-react";

import { Progress as Bar } from "@datenstrecke/ui/components/progress";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { CHAPTERS } from "../model/chapters";
import { tourStart } from "../model/store";
import type { Progress } from "../model/use-progress";

type Row = { icon: LucideIcon; title: string; hint: string; done: boolean };

const Line = ({ icon: Icon, title, hint, done }: Row) => (
  <>
    {done ? (
      <CircleCheckIcon className="size-5 shrink-0 fill-success text-main-foreground" aria-label={t`Done`} />
    ) : (
      <Icon className="size-5 shrink-0 p-0.5 text-muted-foreground" />
    )}
    <span className="min-w-0 flex-1">
      <span className={cn("block truncate font-bold", done && "text-muted-foreground")}>{title}</span>
      <span className="block truncate text-xs text-muted-foreground">{hint}</span>
    </span>
    <ArrowRightIcon className="size-4 shrink-0 opacity-0 group-hover:opacity-60 group-focus-visible:opacity-60" />
  </>
);

const ROW = cn(
  "group flex w-full items-center gap-3 rounded-md px-2 py-1.5 text-left text-sm outline-none hover:bg-accent",
  "focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50",
);

export const GuideProgress = ({ seen, total }: Progress) => (
  <div className="flex items-center gap-3 text-xs text-muted-foreground">
    <Bar value={(100 * seen) / total} aria-label={t`Progress of the guide`} className="h-2.5" />
    <span className="shrink-0 tabular-nums">
      <Trans>
        {seen} of {total}
      </Trans>
    </span>
  </div>
);

/** The chapters, in the order that makes sense. Any of them can come first. */
export function GuideList({ progress, onPick }: { progress: Progress; onPick?: () => void }) {
  const { project, done, own, building, run, open } = progress;
  const waiting = CHAPTERS.some((chapter) => !open(chapter));
  return (
    <>
      {waiting && (
        <p className="flex gap-2 text-xs text-muted-foreground" role="status">
          {building && <Spinner className="mt-px size-3.5 shrink-0" />}
          <span>
            {building
              ? t`The first build is running, for about a minute. The parts in grey open when it has ended.`
              : t`The parts in grey open after the first build.`}{" "}
            {building && run && (
              <Link
                to="/projects/$project/runs/$run"
                params={{ project, run }}
                search={{ env: "prod" }}
                className="text-info-ink hover:underline"
                onClick={onPick}
              >
                <Trans>Watch it</Trans>
              </Link>
            )}
          </span>
        </p>
      )}
      <ul className="-mx-2">
        {CHAPTERS.map((chapter) => (
          <li key={chapter.id}>
            <button
              type="button"
              className={ROW}
              disabled={!open(chapter)}
              onClick={() => {
                onPick?.();
                tourStart(chapter.id);
              }}
            >
              <Line icon={chapter.icon} title={chapter.title} hint={chapter.hint} done={done.includes(chapter.id)} />
            </button>
          </li>
        ))}
        {own && (
          <li>
            <Link to="/" search={{ new: true }} className={ROW} onClick={onPick}>
              <Line
                icon={FolderPlusIcon}
                title={t`Start a project of your own`}
                hint={t`With your files, a database or a repository`}
                done={own.done}
              />
            </Link>
          </li>
        )}
      </ul>
    </>
  );
}
