import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link, useLocation } from "@tanstack/react-router";
import { ChevronsUpDownIcon, XIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { type Stop, STOPS } from "../model/chapters";
import { tourEnd, useGuide } from "../model/store";
import { addressOf, useGuideShow } from "../model/use-guide-show";
import { useParts } from "../model/use-parts";
import { usePlace } from "../model/use-place";
import { type Progress, useProgress } from "../model/use-progress";
import { GuideParts } from "./GuideParts";
import { GuidePicture } from "./GuidePicture";

/**
 * The step of the guide that somebody is at, on a card beside what it is about. The card is there from the first click
 * to the last one, whatever the page does in the meantime, and the page can be used around it.
 */
export function GuideHint() {
  const tour = useGuide((state) => state.tour);
  const progress = useProgress();
  const { project } = useEnvironment();
  const index = STOPS.findIndex(({ chapter, at }) => chapter.id === tour?.chapter && at === tour.step);
  if (!progress || progress.project !== project || index < 0) return null;
  return <Hint index={index} progress={progress} />;
}

const trimmed = (path: string) => path.replace(/\/$/, "");

/**
 * A line around what a step points at, or around the box in its place on a page that is still empty. As a style, it is
 * there whenever the page has the element, wherever that is.
 */
const Highlight = ({ target, pane = false }: { target: string; pane?: boolean | undefined }) => (
  <style>{`@media screen {
    [data-guide="${target}"], main:not(:has([data-guide="${target}"])) [data-slot="empty"] {
      outline: 3px solid var(--main) !important;
      outline-offset: ${pane ? -3 : 3}px !important;
      scroll-margin-top: 1rem;
    }
  }`}</style>
);

/** Whether somebody has gone to another page. A page that is on its way to a step is none. */
function useAway(here: boolean, index: number) {
  const [reached, setReached] = useState(-1);
  useEffect(() => {
    const wait = setTimeout(() => setReached(index), here ? 0 : 1_000);
    return () => clearTimeout(wait);
  }, [here, index]);
  return !here && reached === index;
}

function Hint({ index, progress }: { index: number; progress: Progress }) {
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
  const away = useAway(here, index);
  const picture = step.needs && parts && !parts.built[step.needs.built] ? step.needs.picture : undefined;

  const card = useRef<HTMLElement>(null);
  usePlace(card, { target: step.target, here, away });

  // The keyboard is enough to click through. `Back` keeps the focus as well.
  const forward = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!card.current?.contains(document.activeElement)) forward.current?.focus({ preventScroll: true });
  }, [index]);

  return (
    // The key comes up from the buttons, which are all that has the focus here.
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <section
      ref={card}
      aria-label={t`Guide`}
      data-slot="guide-hint"
      className="fixed top-0 left-0 z-40 flex w-80 animate-in flex-col gap-3 rounded-md border bg-popover p-4 text-popover-foreground shadow-md fade-in max-sm:w-[calc(100vw-2rem)] print:hidden"
      onKeyDown={(event) => event.key === "Escape" && !event.defaultPrevented && tourEnd()}
    >
      {here && <Highlight target={step.target} pane={step.pane} />}
      <div className="-my-1 flex items-center gap-2">
        <GuideParts progress={progress} side="top">
          <Button size="xs" variant="ghost" className="-ml-1.5 min-w-0 shrink" title={t`All parts of the guide`}>
            <chapter.icon /> <span className="truncate">{chapter.title}</span>
            <ChevronsUpDownIcon className="opacity-50" />
          </Button>
        </GuideParts>
        <span className="mr-auto shrink-0 text-xs text-muted-foreground tabular-nums">
          <Trans>
            {at + 1} of {chapter.steps.length}
          </Trans>
        </span>
        <IconButton label={t`Close the guide`} size="icon-xs" className="-mr-1" onClick={tourEnd}>
          <XIcon />
        </IconButton>
      </div>
      {picture && !away && <GuidePicture picture={picture} />}
      <div aria-live="polite" className="space-y-1">
        <h2 className="font-bold">{step.title}</h2>
        {!away && <p className="text-sm text-muted-foreground">{step.text}</p>}
      </div>
      {picture && !away && (
        <p className="text-xs text-muted-foreground" role="status">
          {building
            ? t`The build is still running. The page fills by itself, so just go on.`
            : t`Nothing is built here yet.`}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-end gap-2">
        {away ? (
          <Button
            size="sm"
            variant="outline"
            className="mr-auto"
            onClick={() => {
              // `Back` comes to this place, where nobody wants to press Enter next.
              forward.current?.focus();
              void show(project, stop);
            }}
          >
            <Trans>Show this step</Trans>
          </Button>
        ) : (
          before && (
            <Button size="sm" variant="outline" className="mr-auto" onClick={() => void show(project, before)}>
              <Trans>Back</Trans>
            </Button>
          )
        )}
        <Button
          ref={forward}
          size="sm"
          className="min-w-20"
          onClick={() => (next ? void show(project, next) : tourEnd())}
        >
          {next ? t`Next` : t`Done`}
        </Button>
        {!next && own?.done === false && (
          <Button size="sm" variant="outline" className="w-full" asChild>
            <Link to="/" search={{ new: true }} onClick={tourEnd}>
              <Trans>Start a project of your own</Trans>
            </Link>
          </Button>
        )}
      </div>
    </section>
  );
}
