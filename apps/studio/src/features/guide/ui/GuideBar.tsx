import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link, useLocation } from "@tanstack/react-router";
import { ChevronsUpDownIcon, XIcon } from "lucide-react";
import { useEffect, useRef } from "react";

import { useEnvironment } from "@/entities/environment";
import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { type Stop, STOPS } from "../model/chapters";
import { tourEnd, useGuide } from "../model/store";
import { addressOf, useGuideShow } from "../model/use-guide-show";
import { useParts } from "../model/use-parts";
import { type Progress, useProgress } from "../model/use-progress";
import { useScrollTo } from "../model/use-scroll-to";
import { GuideParts } from "./GuideParts";
import { GuidePicture } from "./GuidePicture";

/**
 * The step of the guide that somebody is at, below the page that it is about. It has a place of its own there, so it
 * covers nothing, its buttons stay where they are, and the page can be used in the meantime.
 */
export function GuideBar() {
  const tour = useGuide((state) => state.tour);
  const progress = useProgress();
  const { project } = useEnvironment();
  const index = STOPS.findIndex(({ chapter, at }) => chapter.id === tour?.chapter && at === tour.step);
  if (!progress || progress.project !== project || index < 0) return null;
  return <Bar index={index} progress={progress} />;
}

const trimmed = (path: string) => path.replace(/\/$/, "");

/** A line around what a step points at. As a style, it is there whenever the page has the element, wherever that is. */
const Highlight = ({ target, pane = false }: { target: string; pane?: boolean | undefined }) => (
  <style>{`@media screen {
    [data-guide="${target}"] {
      outline: 3px solid var(--main) !important;
      outline-offset: ${pane ? -3 : 3}px !important;
      scroll-margin-top: 1rem;
    }
  }`}</style>
);

function Bar({ index, progress }: { index: number; progress: Progress }) {
  const { project, own } = progress;
  const building = progress.building !== undefined;
  const stop = STOPS[index] as Stop;
  const { chapter, step, at } = stop;
  const before = STOPS[index - 1];
  const next = STOPS[index + 1];
  const show = useGuideShow();
  const parts = useParts(project, building);
  const { pathname } = useLocation();
  const here = !parts || trimmed(pathname) === trimmed(addressOf(stop, project, parts.subjects).to);
  const picture = step.needs && parts && !parts.built[step.needs.built] ? step.needs.picture : undefined;
  useScrollTo(step.target, here);

  // The keyboard is enough to click through. `Back` keeps the focus as well.
  const bar = useRef<HTMLElement>(null);
  const forward = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!bar.current?.contains(document.activeElement)) forward.current?.focus({ preventScroll: true });
  }, [index]);

  return (
    // The key comes up from the buttons, which are all that has the focus here.
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <section
      ref={bar}
      aria-label={t`Guide`}
      data-slot="guide-bar"
      className="relative shrink-0 border-t bg-card px-4 py-3 print:hidden"
      onKeyDown={(event) => event.key === "Escape" && !event.defaultPrevented && tourEnd()}
    >
      <div
        aria-hidden
        className="absolute top-0 left-0 h-1 bg-main transition-[width]"
        style={{ width: `${(100 * (index + 1)) / STOPS.length}%` }}
      />
      {here && <Highlight target={step.target} pane={step.pane} />}
      <div className="mx-auto flex max-w-4xl gap-5">
        {picture && <GuidePicture picture={picture} />}
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <div className="flex items-center gap-2">
            <GuideParts progress={progress} side="top">
              <Button size="xs" variant="ghost" className="-ml-1.5" title={t`All parts of the guide`}>
                <chapter.icon /> {chapter.title} <ChevronsUpDownIcon className="opacity-50" />
              </Button>
            </GuideParts>
            <span className="mr-auto text-xs text-muted-foreground tabular-nums">
              <Trans>
                {at + 1} of {chapter.steps.length}
              </Trans>
            </span>
            <IconButton label={t`Close the guide`} size="icon-xs" onClick={tourEnd}>
              <XIcon />
            </IconButton>
          </div>
          <div aria-live="polite" className="min-h-16 flex-1 space-y-1">
            <h2 className="font-bold">{step.title}</h2>
            <p className="text-sm text-muted-foreground">{step.text}</p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {picture && (
              <p className="flex-1 text-xs text-muted-foreground" role="status">
                {building
                  ? t`The build is still running. The page fills by itself, so just go on.`
                  : t`Nothing is built here yet.`}
              </p>
            )}
            {!here && (
              // A page that is on its way needs no button to it.
              <Button
                size="sm"
                variant="ghost"
                className="animate-in delay-1000 fade-in fill-mode-backwards"
                onClick={() => void show(project, stop)}
              >
                <Trans>Show this step</Trans>
              </Button>
            )}
            {before && (
              <Button size="sm" variant="outline" onClick={() => void show(project, before)}>
                <Trans>Back</Trans>
              </Button>
            )}
            {!next && own?.done === false && (
              <Button size="sm" variant="outline" asChild>
                <Link to="/" search={{ new: true }} onClick={tourEnd}>
                  <Trans>Start a project of your own</Trans>
                </Link>
              </Button>
            )}
            <Button
              ref={forward}
              size="sm"
              className="min-w-20"
              onClick={() => (next ? void show(project, next) : tourEnd())}
            >
              {next ? t`Next` : t`Done`}
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}
