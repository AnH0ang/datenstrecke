import { Settings2Icon } from "lucide-react";

import { Button } from "@/shared/ui/button";
import { Label } from "@/shared/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { Switch } from "@/shared/ui/switch";

import type { Draft } from "../model/draft";
import { SendSettings } from "./SendSettings";

type Props = { draft: Draft; onChange: (change: Partial<Draft>) => void };

/** Who gets to see the report. Its title and its description are changed where they stand. */
export function ReportSettings({ draft, onChange }: Props) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" aria-label="Sharing">
          <Settings2Icon /> <span className="max-sm:hidden">Sharing</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-88 max-w-[calc(100vw-2rem)] space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <Label htmlFor="report-viewers">For viewers too</Label>
            <p className="text-xs text-muted-foreground">
              Once it is published, people who may not see rows see these numbers. A chart, a table and the values of a
              filter can show what single rows hold.
            </p>
          </div>
          <Switch id="report-viewers" checked={draft.viewers} onCheckedChange={(viewers) => onChange({ viewers })} />
        </div>
        <SendSettings to={draft.send_to} onChange={(send_to) => onChange({ send_to })} />
      </PopoverContent>
    </Popover>
  );
}
