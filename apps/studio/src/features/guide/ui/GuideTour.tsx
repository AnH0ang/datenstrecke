import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useLocation, useNavigate } from "@tanstack/react-router";
import { XIcon } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";

import { nodeListOptions, reportListOptions } from "@/shared/api";
import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Popover, PopoverAnchor, PopoverContent } from "@datenstrecke/ui/components/popover";

import { type Chapter, chapterNext, CHAPTERS, type Subjects } from "../model/chapters";
import { chapterDone, tourEnd, tourMove, tourStart, useGuide } from "../model/store";
import { type Progress, useProgress } from "../model/use-progress";
import { type Box, useTarget } from "../model/use-target";

/** Shows the chapter that somebody has chosen, over whatever page it is about. It is mounted once. */
export function GuideTour() {
  const tour = useGuide((state) => state.tour);
  const progress = useProgress();
  const chapter = CHAPTERS.find(({ id }) => id === tour?.chapter);
  if (!tour || !chapter || !progress) return null;
  return <Tour key={chapter.id} chapter={chapter} at={tour.step} progress={progress} />;
}

/** The parts of the churn example, or else the first ones that the project has. */
function useSubjects(project: string): Subjects | undefined {
  const nodes = useQuery(nodeListOptions({ path: { project }, query: { env: "prod" } }));
  const reports = useQuery(reportListOptions({ path: { project } }));
  return useMemo(() => {
    if (nodes.isPending || reports.isPending) return undefined;
    const data = (nodes.data?.nodes ?? []).filter(({ role }) => role === "dataset");
    const tables = data.filter(({ kind, transform }) => kind === "table" && transform);
    const table = tables.find(({ node }) => node === "features") ?? tables[0];
    return {
      dataset: table?.node,
      flow: table?.flow,
      model: data.find(({ kind }) => kind === "model")?.node,
      report: reports.data?.reports[0]?.name,
    };
  }, [nodes.data, nodes.isPending, reports.data, reports.isPending]);
}

const trimmed = (path: string) => path.replace(/\/$/, "");

type Side = "top" | "right" | "bottom" | "left";
const WIDTH = 340;
const HEIGHT = 240;

/** Beside the element where there is room, or else over its lower edge. Without one, at the bottom of the window. */
function placeOf(box: Box | null): { side: Side; anchor: Box } {
  const { innerWidth, innerHeight } = window;
  const whole = box ?? { left: 0, top: 0, width: innerWidth, height: innerHeight };
  if (box) {
    if (innerHeight - box.top - box.height > HEIGHT) return { side: "bottom", anchor: box };
    if (box.top > HEIGHT) return { side: "top", anchor: box };
    if (box.left > WIDTH) return { side: "left", anchor: box };
    if (innerWidth - box.left - box.width > WIDTH) return { side: "right", anchor: box };
  }
  const anchor = { left: whole.left + whole.width / 2, top: whole.top + whole.height - 24, width: 0, height: 0 };
  return { side: "top", anchor };
}

function Tour({ chapter, at, progress }: { chapter: Chapter; at: number; progress: Progress }) {
  const { project, done, open } = progress;
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const subjects = useSubjects(project);
  const step = chapter.steps[at];
  const place = subjects && step?.place(subjects);
  const address = place && `/projects/${encodeURIComponent(project)}${place.page}`;
  const arrived = address !== undefined && trimmed(pathname) === trimmed(address);
  const box = useTarget(step?.target ?? "", arrived);
  const last = at === chapter.steps.length - 1;
  const next = last ? chapterNext(chapter.id, done, open) : undefined;
  /** Nothing is left but the last item of the list. */
  const own =
    last && progress.own?.done === false && CHAPTERS.every(({ id }) => id === chapter.id || done.includes(id));
  const forward = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (place && address) void navigate({ to: address, search: { env: "prod", ...place.search } } as never);
    // Only another step leads to another page. What somebody does on the page is up to them.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [at, address]);

  // Whoever leaves the page has seen enough.
  const reached = useRef(-1);
  useEffect(() => {
    if (arrived) reached.current = at;
    else if (reached.current === at) tourEnd();
  }, [arrived, at]);

  const shown = box !== undefined;
  useEffect(() => {
    if (!shown) return;
    if (last) chapterDone(chapter.id);
    forward.current?.focus();
  }, [shown, at, last, chapter.id]);

  if (!step || box === undefined) return null;
  const { side, anchor } = placeOf(box);
  return (
    <>
      {box && (
        <div
          aria-hidden
          data-slot="guide-spotlight"
          className="pointer-events-none fixed z-40 rounded-lg print:hidden"
          style={{ ...box, boxShadow: "inset 0 0 0 3px var(--main), 0 0 0 100vmax rgb(0 0 0 / 0.4)" }}
        />
      )}
      <Popover open onOpenChange={(stays) => !stays && tourEnd()}>
        <PopoverAnchor className="pointer-events-none fixed" style={anchor} />
        <PopoverContent
          side={side}
          sideOffset={12}
          collisionPadding={16}
          updatePositionStrategy="always"
          aria-labelledby="guide-title"
          aria-describedby="guide-text"
          className="w-80 max-w-[calc(100vw-2rem)] space-y-3 print:hidden"
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            forward.current?.focus();
          }}
          // The page stays usable, so a click there is not the end.
          onInteractOutside={(event) => event.preventDefault()}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-muted-foreground">
              <Trans>
                {chapter.title} · {at + 1} of {chapter.steps.length}
              </Trans>
            </span>
            <IconButton label={t`Close the guide`} size="icon-xs" className="-my-1 -mr-1" onClick={tourEnd}>
              <XIcon />
            </IconButton>
          </div>
          <div className="space-y-1">
            <h2 id="guide-title" className="font-bold">
              {step.title}
            </h2>
            <p id="guide-text" className="text-sm text-muted-foreground">
              {step.text}
            </p>
          </div>
          {(next || own) && (
            <p className="text-xs text-muted-foreground">
              {next ? t`Next part: ${next.title}` : t`That was all of it. Your own data comes next.`}
            </p>
          )}
          <div className="flex items-center justify-end gap-2">
            {at > 0 && (
              <Button size="sm" variant="ghost" className="mr-auto" onClick={() => tourMove(at - 1)}>
                <Trans>Back</Trans>
              </Button>
            )}
            {(next || own) && (
              <Button size="sm" variant="outline" onClick={tourEnd}>
                <Trans>Done</Trans>
              </Button>
            )}
            <Button
              ref={forward}
              size="sm"
              onClick={() => {
                if (next) return tourStart(next.id);
                if (!last) return tourMove(at + 1);
                tourEnd();
                if (own) void navigate({ to: "/", search: { new: true } });
              }}
            >
              {next ? t`Next part` : own ? t`New project` : last ? t`Done` : t`Next`}
            </Button>
          </div>
        </PopoverContent>
      </Popover>
    </>
  );
}
