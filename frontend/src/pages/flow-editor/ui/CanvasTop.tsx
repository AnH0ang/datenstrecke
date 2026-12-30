import type { ReactNode } from "react";

type Props = {
  /** How things are: the check, the last run, and what is stale. */
  status: ReactNode;
  /** What somebody has to know before they go on. A narrow canvas has a line of its own for it. */
  notice: ReactNode;
  /** Open a pane beside the canvas. */
  panes: ReactNode;
};

/** The row over the top of the canvas. Between its parts, the canvas can still be dragged. */
export const CanvasTop = ({ status, notice, panes }: Props) => (
  <div className="pointer-events-none absolute inset-x-0 top-0 z-10 grid grid-cols-[1fr_auto] items-center gap-2 p-4 *:pointer-events-auto @2xl:grid-cols-[1fr_auto_1fr]">
    <div className="flex flex-wrap gap-1.5 justify-self-start">{status}</div>
    <div className="flex gap-2 justify-self-end @2xl:col-start-3 @2xl:row-start-1">{panes}</div>
    {notice && (
      <div className="col-span-full justify-self-center @2xl:col-span-1 @2xl:col-start-2 @2xl:row-start-1">
        {notice}
      </div>
    )}
  </div>
);
