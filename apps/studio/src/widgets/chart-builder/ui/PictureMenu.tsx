import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { DownloadIcon } from "lucide-react";
import type { RefObject } from "react";
import { toast } from "sonner";

import type { ChartCreateOutput } from "@/shared/api";
import { colorsOf } from "@/shared/lib/color";
import { download, pngOf } from "@/shared/lib/download";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

import { pictureOf } from "../model/picture";
import { chartNote } from "./ChartPlot";
import { colorOf } from "./colors";

type Props = {
  /** What the chart is drawn in. */
  holder: RefObject<HTMLElement | null>;
  title: string;
  answer: ChartCreateOutput | undefined;
  /** Without its name, where there is little room. */
  small?: boolean;
};

/** Saves a chart as it is drawn on the page. */
export function PictureMenu({ holder, title, answer, small }: Props) {
  const save = async (kind: "png" | "svg") => {
    if (!holder.current || !answer) return;
    const named = answer.series.filter((name) => name !== "");
    const paint = colorsOf(named.map((name, index) => colorOf(name, index).slice(4, -1)));
    const picture = pictureOf(holder.current, {
      title,
      note: chartNote(answer),
      legend: named.map((name, index) => ({ name, color: paint[colorOf(name, index).slice(4, -1)] ?? "" })),
    });
    if (!picture) return;
    const name = title.replaceAll(/[^\p{L}\p{N}]+/gu, "-").toLowerCase() || "chart";
    download(`${name}.${kind}`, kind === "png" ? await pngOf(picture) : new Blob([picture], { type: "image/svg+xml" }));
  };
  const start = (kind: "png" | "svg") => void save(kind).catch((error: Error) => toast.error(error.message));
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        {small ? (
          <Button variant="ghost" size="icon-sm" aria-label={t`Save the chart as a picture`} disabled={!answer}>
            <DownloadIcon />
          </Button>
        ) : (
          <Button variant="outline" size="sm" disabled={!answer}>
            <DownloadIcon /> <Trans>Picture</Trans>
          </Button>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => start("png")}>
          <Trans>Picture (PNG)</Trans>
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => start("svg")}>
          <Trans>Picture (SVG)</Trans>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
