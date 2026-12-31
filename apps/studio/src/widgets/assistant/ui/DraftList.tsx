import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";

/** What the model proposes, with a box for each to take it or to leave it out. Nothing is done before the click. */
export function DraftList<Item>({
  title,
  hint,
  items,
  nameOf,
  isGood = () => true,
  actionOf,
  children,
  onAnswer,
}: {
  title: string;
  hint: ReactNode;
  items: Item[];
  nameOf: (item: Item) => string;
  /** The others are not chosen at first. */
  isGood?: (item: Item) => boolean;
  /** The words of the button, for how many are taken. */
  actionOf: (count: number) => string;
  children: (item: Item) => ReactNode;
  onAnswer: (taken: Item[]) => void;
}) {
  const card = useRef<HTMLElement>(null);
  const [taken, setTaken] = useState(() => items.map(isGood));
  // The pane follows the end of an answer, but this is read from the top.
  useEffect(() => {
    card.current?.scrollIntoView({ block: "start" });
  }, []);
  const chosen = items.filter((_, index) => taken[index]);
  return (
    <section ref={card} className="scroll-mt-4 rounded-lg border bg-card text-sm shadow-xs" aria-label={title}>
      <p className="px-3 py-2">
        <span className="font-bold">{title}.</span> {hint}
      </p>
      <ul>
        {items.map((item, index) => (
          <li key={nameOf(item)} className="flex items-start gap-2 border-t px-3 py-3">
            <Checkbox
              className="mt-0.5"
              aria-label={t`Take ${nameOf(item)}`}
              checked={taken[index] ?? false}
              onCheckedChange={(checked) => setTaken(taken.with(index, checked === true))}
            />
            <div className="min-w-0 flex-1 space-y-2">{children(item)}</div>
          </li>
        ))}
      </ul>
      <div className="sticky -bottom-4 flex gap-2 rounded-b-lg border-t bg-card px-3 py-2">
        <Button size="sm" disabled={!chosen.length} onClick={() => onAnswer(chosen)}>
          {actionOf(chosen.length)}
        </Button>
        <Button size="sm" variant="outline" onClick={() => onAnswer([])}>
          <Trans>Take none</Trans>
        </Button>
      </div>
    </section>
  );
}
