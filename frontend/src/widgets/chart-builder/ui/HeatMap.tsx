import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { useState } from "react";

import type { ChartCreateOutput } from "@/shared/api";
import { figure } from "@/shared/lib/format";
import { useSize } from "@/shared/lib/hooks/use-width";

import { cellsOf } from "../model/shape";
import { type ChartSpec, MEASURES } from "../model/spec";
import { tintOf } from "./colors";
import { PlotCard } from "./PlotCard";

/** The space for the names of the rows, the names of the columns, and what the colors mean. */
const [LEFT, BOTTOM, TOP] = [96, 22, 28];
const LETTER = 6.7;

const short = (text: string, most: number) => (text.length > most ? `${text.slice(0, most - 1)}…` : text);

/** A value for each pair of places, as the strength of one color. */
export function HeatMap({ spec, answer, fill }: { spec: ChartSpec; answer: ChartCreateOutput; fill: boolean }) {
  const [holder, width, room] = useSize<HTMLDivElement>();
  const [pointed, setPointed] = useState<[number, number] | null>(null);
  const { columns, rows, values, low, high } = cellsOf(answer);
  const wide = Math.max((width - LEFT) / Math.max(columns.length, 1), 1);
  const least = rows.length > 24 ? 14 : 28;
  const tall = fill ? Math.max((room - TOP - BOTTOM) / Math.max(rows.length, 1), least) : least;
  const height = TOP + rows.length * tall + BOTTOM;
  const gap = wide > 6 ? 2 : 0;
  // As many names below the columns as have room.
  const step = Math.ceil((Math.max(...columns.map((name) => Math.min(name.length, 12)), 1) * LETTER + 8) / wide);
  const part = (value: number) => (high > low ? (value - low) / (high - low) : 1);
  const [row, column] = pointed ?? [-1, -1];
  const value = values[row]?.[column];
  const measure = spec.measure ?? "count";
  return (
    <div ref={holder} className={cn("relative w-full", fill && "@2xl:h-full")} onPointerLeave={() => setPointed(null)}>
      {width > 0 && (
        <svg
          data-plot
          role="img"
          aria-label={t`${rows.length} rows and ${columns.length} columns of colored cells, from ${figure(low)} to ${figure(high)}`}
          viewBox={`0 0 ${width} ${height}`}
          width={width}
          height={height}
          className="block h-auto max-w-full"
        >
          <g className="fill-muted-foreground text-[0.6875rem]">
            <text x={LEFT + 1} y={14}>
              {figure(low)}
            </text>
            {Array.from({ length: 12 }, (_, index) => (
              <rect
                key={index}
                x={LEFT + 8 + figure(low).length * LETTER + index * 10}
                y={5}
                width={10}
                height={11}
                style={{ fill: tintOf(index / 11) }}
              />
            ))}
            <text x={LEFT + 14 + figure(low).length * LETTER + 120} y={14}>
              {figure(high)}
            </text>
          </g>
          {rows.map((name, index) => (
            <text
              key={name}
              x={LEFT - 8}
              y={TOP + index * tall + tall / 2 + 4}
              textAnchor="end"
              className="fill-muted-foreground font-mono text-[0.6875rem]"
            >
              <title>{name}</title>
              {short(name, 13)}
            </text>
          ))}
          {columns.map(
            (name, index) =>
              index % step === 0 && (
                <text
                  key={name}
                  x={LEFT + index * wide + wide / 2}
                  y={height - 6}
                  textAnchor="middle"
                  className="fill-muted-foreground text-[0.6875rem]"
                >
                  {short(name, 12)}
                </text>
              ),
          )}
          {values.map((line, down) =>
            line.map((cell, across) => (
              <rect
                key={`${down} ${across}`}
                x={LEFT + across * wide}
                y={TOP + down * tall}
                width={Math.max(wide - gap, 0.5)}
                height={tall - gap}
                style={{ fill: cell === null ? "var(--muted)" : tintOf(part(cell)) }}
                stroke={down === row && across === column ? "var(--foreground)" : "none"}
                strokeWidth={2}
                onPointerEnter={() => setPointed([down, across])}
              />
            )),
          )}
        </svg>
      )}
      {pointed && (
        <div
          className="pointer-events-none absolute z-10 -translate-y-full"
          style={{
            top: TOP + row * tall - 6,
            // On the side of the cell where there is more room.
            ...(column < columns.length / 2
              ? { left: LEFT + column * wide }
              : { right: width - LEFT - (column + 1) * wide }),
          }}
        >
          <PlotCard
            title={`${rows[row]} · ${columns[column]}`}
            lines={[
              [
                measure === "count" ? MEASURES.count : t`${MEASURES[measure]} of ${spec.y ?? ""}`,
                value === null || value === undefined ? t`none` : figure(value),
              ],
            ]}
          />
        </div>
      )}
    </div>
  );
}
