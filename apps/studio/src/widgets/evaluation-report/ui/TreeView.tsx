import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { useMemo } from "react";

import { count, percent } from "@/shared/lib/format";

import { type Branch, short, type Tree } from "../model/report";
import { treePlace } from "../model/tree";

const [WIDTH, HEIGHT, GAP_X, GAP_Y] = [188, 54, 44, 10];

type Props = {
  tree: Tree;
  /** What stands behind the number of a node, such as `wrong`. */
  word?: string;
  /** From 0 to 1, how much a node stands out. */
  weight: (node: Branch, nodes: Branch[]) => number;
  color: string;
};

/** A decision tree from left to right. Every node says what is true for its rows. */
export function TreeView({ tree, word, weight, color }: Props) {
  const { placed, lines, depth } = useMemo(() => treePlace(tree.nodes), [tree]);
  const at = (node: { depth: number; line: number }) => ({
    x: node.depth * (WIDTH + GAP_X),
    y: node.line * (HEIGHT + GAP_Y),
  });
  const whole = tree.nodes[0]?.rows;
  const [width, height] = [(depth + 1) * WIDTH + depth * GAP_X, lines * (HEIGHT + GAP_Y) - GAP_Y];
  return (
    <div className="max-h-160 overflow-auto p-1" tabIndex={0} role="region" aria-label={t`Tree`}>
      <div className="in-pixels relative" style={{ width, height }}>
        <svg width={width} height={height} className="absolute inset-0" aria-hidden>
          {placed.map((node) => {
            const above = node.parent === null ? undefined : placed[node.parent];
            if (!above) return null;
            const [from, to] = [at(above), at(node)];
            const [x0, y0] = [from.x + WIDTH, from.y + HEIGHT / 2];
            const [x1, y1] = [to.x, to.y + HEIGHT / 2];
            // The more rows take a branch, the thicker it is.
            const thick = node.rows !== null && whole ? 1.5 + (node.rows / whole) * 8 : 2;
            return (
              <path
                key={node.index}
                d={`M ${x0} ${y0} C ${x0 + GAP_X / 2} ${y0}, ${x1 - GAP_X / 2} ${y1}, ${x1} ${y1}`}
                fill="none"
                stroke="var(--muted-foreground)"
                strokeOpacity={0.5}
                strokeWidth={thick}
              />
            );
          })}
        </svg>
        <ul>
          {placed.map((node) => {
            const { x, y } = at(node);
            const value =
              node.value === null
                ? ""
                : tree.unit === "share"
                  ? percent(node.value)
                  : `${node.value > 0 && tree.unit === "score" ? "+" : ""}${short(node.value)}`;
            const cut = !node.leaf && !placed.some((other) => other.parent === node.index);
            return (
              <li
                key={node.index}
                title={node.path.join(`\n${t`and`} `)}
                className={cn(
                  "absolute flex flex-col justify-center overflow-hidden rounded-md border bg-card px-2.5 text-xs",
                  cut && "border-dashed",
                )}
                style={{
                  left: x,
                  top: y,
                  width: WIDTH,
                  height: HEIGHT,
                  background: `color-mix(in oklab, ${color} ${Math.round(weight(node, tree.nodes) * 50)}%, var(--card))`,
                }}
              >
                <span className="truncate font-mono text-[11px]">{node.rule || t`All rows`}</span>
                <span className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-sm font-bold tabular-nums">
                    {value} {node.label || word}
                  </span>
                  {node.rows !== null && (
                    <span className="shrink-0 text-muted-foreground tabular-nums">
                      <Trans>{count(node.rows)} rows</Trans>
                    </span>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
