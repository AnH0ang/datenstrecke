import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Settings2Icon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";
import { Label } from "@datenstrecke/ui/components/label";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { Switch } from "@datenstrecke/ui/components/switch";

import type { Draft } from "../model/draft";
import { SendSettings } from "./SendSettings";

type Props = { draft: Draft; onChange: (change: Partial<Draft>) => void };

/** Who gets to see the report. Its title and its description are changed where they stand. */
export function ReportSettings({ draft, onChange }: Props) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" aria-label={t`Sharing`}>
          <Settings2Icon />{" "}
          <span className="max-sm:hidden">
            <Trans>Sharing</Trans>
          </span>
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-88 max-w-[calc(100vw-2rem)] space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <Label htmlFor="report-viewers">
              <Trans>For viewers too</Trans>
            </Label>
            <p className="text-xs text-muted-foreground">
              <Trans>
                Once it is published, people who may not see rows see these numbers. A chart, a table and the values of
                a filter can show what single rows hold.
              </Trans>
            </p>
          </div>
          <Switch id="report-viewers" checked={draft.viewers} onCheckedChange={(viewers) => onChange({ viewers })} />
        </div>
        <SendSettings to={draft.send_to} onChange={(send_to) => onChange({ send_to })} />
      </PopoverContent>
    </Popover>
  );
}
