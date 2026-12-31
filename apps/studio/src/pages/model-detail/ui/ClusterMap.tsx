import { t } from "@lingui/core/macro";
import { Scatter, ScatterChart, XAxis, YAxis } from "recharts";

import type { Clustering } from "@/shared/api";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@datenstrecke/ui/components/chart";

import { colorOf, middlesOf } from "../model/clusters";

type Props = Pick<Clustering, "clusters" | "picture"> & { picked: number | null };
type Shown = { x: number; y: number; place: number };
type DotProps = { cx?: number; cy?: number; payload?: Shown };

const config = {} satisfies ChartConfig;
/** The two directions in which rows differ the most have no unit, so the axes have no numbers. */
const axis = { type: "number", domain: ["dataMin", "dataMax"], tick: false, axisLine: false, tickLine: false } as const;

/** Rows on a flat map. The number of a cluster stands in the middle of its rows. */
export function ClusterMap({ clusters, picture, picked }: Props) {
  const faded = (place: number) => picked !== null && picked !== place;
  const points = picture.points
    .map(([x = 0, y = 0, place = 0]) => ({ x, y, place }))
    // What is singled out lies on top.
    .toSorted((a, b) => Number(faded(b.place)) - Number(faded(a.place)));
  const dot = ({ cx, cy, payload: { place } = { x: 0, y: 0, place: 0 } }: DotProps) => (
    <circle
      cx={cx}
      cy={cy}
      r={3.5}
      fill={faded(place) ? "var(--muted-foreground)" : colorOf(place)}
      fillOpacity={faded(place) ? 0.18 : 0.65}
    />
  );
  const middle = ({ cx, cy, payload: { place } = { x: 0, y: 0, place: 0 } }: DotProps) => (
    <g opacity={faded(place) ? 0.35 : 1} pointerEvents="none">
      <circle cx={cx} cy={cy} r={11} fill="var(--card)" stroke={colorOf(place)} strokeWidth={3} />
      <text x={cx} y={cy} dy="0.35em" textAnchor="middle" fill="var(--foreground)" fontSize={11} fontWeight={700}>
        {place + 1}
      </text>
    </g>
  );
  return (
    <ChartContainer
      config={config}
      className="aspect-auto h-80 w-full"
      role="img"
      aria-label={t`${points.length} rows of ${clusters.length} clusters on a map`}
    >
      <ScatterChart margin={{ left: 0, right: 0, top: 0, bottom: 0 }}>
        <XAxis dataKey="x" height={1} padding={{ left: 14, right: 14 }} {...axis} />
        <YAxis dataKey="y" width={1} padding={{ top: 14, bottom: 14 }} {...axis} />
        <ChartTooltip
          cursor={false}
          content={({ active, payload }) => {
            const place = (payload?.[0]?.payload as Shown | undefined)?.place;
            return active && place !== undefined ? (
              <div className="rounded-lg border bg-secondary-background px-2.5 py-1.5 text-xs font-bold shadow-xs">
                {clusters[place]?.name}
              </div>
            ) : null;
          }}
        />
        <Scatter data={points} shape={dot} isAnimationActive={false} />
        <Scatter data={middlesOf(picture.points, clusters.length)} shape={middle} isAnimationActive={false} />
      </ScatterChart>
    </ChartContainer>
  );
}
