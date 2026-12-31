import { plural } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CopyIcon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";

type Props = {
  /** Nothing when a single cell or none is selected. */
  size: { rows: number; columns: number } | undefined;
  /** `header` puts the names of the columns above the cells. */
  onCopy: (header: boolean) => void;
};

/** Says at the bottom of a table how much is selected, and copies it. */
export const Selected = ({ size, onCopy }: Props) => (
  <div role="status" className="sticky bottom-3 left-3 z-20 w-fit">
    {size && (
      <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg border bg-popover px-3 py-1.5 text-xs shadow-sm">
        <span className="tabular-nums">
          {plural(size.rows, { one: "# row", other: "# rows" })},{" "}
          {plural(size.columns, { one: "# column", other: "# columns" })}
        </span>
        <Button size="xs" variant="outline" onClick={() => onCopy(false)}>
          <CopyIcon /> <Trans>Copy</Trans>
        </Button>
        <Button size="xs" variant="outline" onClick={() => onCopy(true)}>
          <Trans>Copy with header</Trans>
        </Button>
      </div>
    )}
  </div>
);
