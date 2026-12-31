import { Trans } from "@lingui/react/macro";
import { ChevronRightIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";

/** A quiet line that opens for a text. */
export const Detail = ({ title, children }: { title: ReactNode; children: ReactNode }) => (
  <Collapsible>
    <CollapsibleTrigger className="group flex w-full items-center gap-2 text-left text-xs text-muted-foreground hover:text-foreground">
      {title}
    </CollapsibleTrigger>
    <CollapsibleContent>
      <pre className="mt-1 max-h-64 overflow-auto rounded-md border bg-secondary-background p-2 font-mono text-xs whitespace-pre-wrap">
        {children}
      </pre>
    </CollapsibleContent>
  </Collapsible>
);

/** Facts that went to the model, for the person who wants to see them. */
export const Told = ({ about, children }: { about: string; children: string }) => (
  <Detail
    title={
      <>
        <ChevronRightIcon className="size-3.5 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
        <Trans>What the model was told about {about}</Trans>
      </>
    }
  >
    {children}
  </Detail>
);
