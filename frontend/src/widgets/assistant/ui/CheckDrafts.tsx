import { stringify } from "yaml";

import { MarkdownLine } from "@/shared/kit";
import { plural } from "@/shared/lib/format";

import type { CheckDraft } from "../model/checks";
import { DraftList } from "./DraftList";

/** Checks that the model chose. What the rows say about each comes from the engine, and the reason from the model. */
export const CheckDrafts = ({
  drafts,
  onAnswer,
}: {
  drafts: CheckDraft[];
  onAnswer: (taken: CheckDraft[]) => void;
}) => (
  <DraftList
    title="Proposed checks"
    hint="They come from the last build. New data has to pass them too, so untick what may change."
    items={drafts}
    nameOf={(draft) => draft.title}
    actionOf={(count) => `Add ${plural(count, "check")}`}
    onAnswer={onAnswer}
  >
    {({ title, found, reason, check, changed }) => (
      <>
        <div>
          <p className="font-bold wrap-break-word">{title}</p>
          <p className="wrap-break-word">
            <MarkdownLine text={reason} />
          </p>
        </div>
        <pre className="overflow-auto rounded-md border bg-secondary-background p-2 font-mono text-xs whitespace-pre-wrap">
          {stringify(check, { lineWidth: 0 }).trimEnd()}
        </pre>
        <p className="text-xs text-muted-foreground">
          In the rows today: {found}.
          {changed && " The assistant set another bound, and nobody has tried it on the rows yet."}
        </p>
      </>
    )}
  </DraftList>
);
