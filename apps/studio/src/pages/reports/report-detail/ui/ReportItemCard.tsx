import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";
import { cn } from "cn";
import { ChartColumnIcon, LockIcon, Maximize2Icon, SquareArrowOutUpRightIcon } from "lucide-react";
import { type ReactNode, useRef, useState } from "react";

import { filtersRead } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { ProjectMarkdown } from "@/entities/flow";
import { listingRead, type ReportItem } from "@/entities/report";
import { ago, moment } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Textarea } from "@datenstrecke/ui/components/textarea";
import { chartNote, ChartPlot, PictureMenu, specMissing, specRead, specTitle } from "@/widgets/chart-builder";

import { answerFit, tableNote } from "../model/listing";
import type { Answer } from "../model/use-report";
import { NumbersButton } from "./NumbersButton";
import { ReportTable } from "./ReportTable";
import { type TileEdit, TileTitle } from "./TileTitle";

type Props = {
  item: ReportItem;
  answer: Answer | undefined;
  /** Whether the numbers are not for this person. The page says why. */
  hidden: boolean;
  /** Whether numbers are on their way. */
  pending: boolean;
  /** Whether it says how old its data is, because the items of the report differ. */
  aged: boolean;
  /** What changes the tile, while somebody edits the report. */
  edit?: TileEdit;
};

/** What a tile is called: its title, or what it shows. */
export function titleOf(item: ReportItem, answer?: Answer): string {
  const spec = item.type === "chart" ? specRead(item) : undefined;
  return item.title || (spec ? specTitle(spec, answer?.chart?.every) : item.type === "table" ? t`Table` : "");
}

/** One part of a report. It fills its place on the page, and on a phone it is as high as it needs to be. */
export function ReportItemCard(props: Props) {
  return props.item.type === "text" ? <TextTile {...props} /> : <DataTile {...props} />;
}

function TextTile({ item, edit }: Props) {
  const text = String(item.text ?? "");
  const written = edit?.selected || (edit && !text);
  return (
    <section className="flex h-full min-w-0 flex-col gap-1 py-1">
      <TileTitle item={item} auto={item.title ?? ""} edit={edit} className="text-lg font-extrabold" />
      {written ? (
        <Textarea
          aria-label={t`Text`}
          className="min-h-9 flex-1 resize-none bg-card"
          value={text}
          placeholder={t`Write in Markdown`}
          onChange={(event) => edit.onChange({ text: event.target.value }, "text")}
        />
      ) : (
        <ProjectMarkdown text={text} page className="max-w-3xl" />
      )}
    </section>
  );
}

function DataTile({ item, answer, hidden, pending, aged, edit }: Props) {
  const plot = useRef<HTMLDivElement>(null);
  const [large, setLarge] = useState(false);
  const { chart, listing, spec, single, unfinished } = shownOf(item, answer);
  const title = titleOf(item, answer);
  const age = aged && answer?.built_at ? t`built ${ago(answer.built_at)}` : "";
  // A number of rows says itself how many there are, and a trend is about a part of them.
  const counted = single && ((spec?.measure ?? "count") === "count" || Boolean(spec?.trend));
  const about = chart && !counted ? chartNote(chart) : listing ? tableNote(listing.table) : "";
  const unfiltered = answer?.unfiltered?.length ? t`not filtered by ${answer.unfiltered.join(", ")}` : "";
  const notes = [about, age, listing?.missing ? t`counting…` : "", unfiltered].filter(Boolean).join(" · ");
  const drawn = <Shown item={item} answer={answer} title={title} fill />;
  let content: ReactNode;
  if (hidden) content = <LockIcon className="size-4 text-muted-foreground" aria-label={t`Not shown`} />;
  else if (unfinished) content = <Empty>{unfinished}</Empty>;
  else if (answer?.error) content = <p className="py-2 text-sm text-destructive-ink">{answer.error}</p>;
  else if (chart || listing) content = drawn;
  else if (pending) content = <Skeleton className={single ? "h-10 w-28" : "h-64 @2xl:h-full"} aria-busy="true" />;
  else
    content = (
      <Empty>
        <Trans>No numbers</Trans>
      </Empty>
    );
  const ready = !edit && !hidden && !answer?.error && Boolean(chart || listing);
  return (
    <Card className="group/card relative h-full min-w-0 gap-2 p-4 print:break-inside-avoid print:shadow-none">
      <div className={cn("flex items-start gap-2", item.hide_title && !item.note && !edit?.selected && "contents")}>
        <div className="min-w-0 flex-1 empty:hidden">
          <TileTitle item={item} auto={title} edit={edit} className={cn(single && "text-muted-foreground")} />
        </div>
        {!edit && (
          // Without a title, the buttons lie over the tile instead of taking a line for themselves.
          <div
            className={cn(
              "-my-1.5 -mr-1.5 flex shrink-0 opacity-0 group-focus-within/card:opacity-100 group-hover/card:opacity-100 pointer-coarse:opacity-100 print:hidden",
              item.hide_title && !item.note && "absolute top-3 right-3 z-10 rounded-md bg-card",
            )}
          >
            <Source item={item} />
            {ready && !single && (
              <>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={t`Enlarge ${title}`}
                  title={t`Enlarge`}
                  onClick={() => setLarge(true)}
                >
                  <Maximize2Icon />
                </Button>
                <NumbersButton title={title} answer={answer as Answer} />
                {chart && <PictureMenu holder={plot} title={title} answer={chart} small />}
              </>
            )}
          </div>
        )}
      </div>
      <div className="relative min-h-0 flex-1">
        {/* It lies in its tile without a size of its own, or a long table would make the row of the page higher. */}
        <div
          ref={plot}
          className={cn(
            "@2xl:absolute @2xl:inset-0 @2xl:overflow-auto print:static print:overflow-visible",
            edit && "pointer-events-none @2xl:overflow-hidden",
          )}
        >
          {content}
        </div>
      </div>
      {notes && !answer?.error && !hidden && (
        <p
          className="truncate text-xs text-muted-foreground"
          title={answer?.built_at ? `${notes}\n${moment(answer.built_at)}` : notes}
        >
          {notes}
        </p>
      )}
      <Dialog open={large} onOpenChange={setLarge}>
        <DialogContent className="flex h-[90svh] flex-col sm:max-w-[min(90vw,1400px)]">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{[item.note, notes].filter(Boolean).join(" · ")}</DialogDescription>
          </DialogHeader>
          <div className="@container relative min-h-0 flex-1">
            <div className="absolute inset-0 overflow-auto">{drawn}</div>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

const Empty = ({ children }: { children: ReactNode }) => (
  <p className="flex h-full min-h-16 items-center justify-center gap-2 text-center text-sm text-muted-foreground">
    <ChartColumnIcon className="size-4 shrink-0" /> {children}
  </p>
);

function shownOf(item: ReportItem, answer: Answer | undefined) {
  const spec = item.type === "chart" ? specRead(item) : undefined;
  const sourced = Boolean(item.dataset || item.query);
  return {
    spec,
    single: spec?.kind === "figure",
    chart: spec ? answer?.chart : undefined,
    listing: item.type === "table" && answer?.table ? answerFit(item, answer.table) : undefined,
    unfinished: sourced ? spec && specMissing(spec) : t`Choose what it shows`,
  };
}

/** The numbers themselves: a drawing, one number, or rows. */
export function Shown({
  item,
  answer,
  title,
  fill = false,
}: {
  item: ReportItem;
  answer: Answer | undefined;
  title: string;
  fill?: boolean;
}) {
  const { chart, listing, spec, single } = shownOf(item, answer);
  if (listing) return <ReportTable table={listing.table} title={title} colors={listingRead(item).colors} />;
  if (!chart || !spec) return null;
  if (!chart.points.length && !single)
    return (
      <p className="py-10 text-center text-sm text-muted-foreground">
        <Trans>No rows to draw</Trans>
      </p>
    );
  return <ChartPlot spec={spec} answer={chart} height="h-64" fill={fill} />;
}

/** Leads to where the numbers can be explored. */
function Source({ item }: { item: ReportItem }) {
  const { project, env, allowed } = useEnvironment();
  if (allowed("dataset:preview")) return null;
  const spec = item.type === "chart" ? specRead(item) : undefined;
  const filters = filtersRead(item.filters);
  return (
    <Button variant="ghost" size="icon-sm" asChild>
      {item.query ? (
        <Link
          to="/projects/$project/query"
          params={{ project }}
          search={{ env, query: item.query, ...(spec ? { chart: spec } : {}) }}
          state={{ run: true }}
          aria-label={t`Open the query`}
          title={t`Open the query`}
        >
          <SquareArrowOutUpRightIcon />
        </Link>
      ) : (
        <Link
          to="/projects/$project/datasets/$node"
          params={{ project, node: item.dataset ?? "" }}
          search={{
            env,
            tab: spec ? ("charts" as const) : ("data" as const),
            ...(filters.length ? { filters } : {}),
            ...(spec ? { chart: spec } : {}),
          }}
          aria-label={t`Open the dataset`}
          title={t`Open the dataset`}
        >
          <SquareArrowOutUpRightIcon />
        </Link>
      )}
    </Button>
  );
}
