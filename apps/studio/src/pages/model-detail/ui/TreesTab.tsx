import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { modelTreeGetOptions, type Version } from "@/shared/api";
import { IconButton, Loaded } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Plot, type Tree, TreeView } from "@/widgets/evaluation-report";

const UNITS: Record<string, string> = {
  share: t`Each node shows the share of its rows that have the class`,
  value: t`Each node shows the average of its rows`,
  score: t`Each node shows what it adds to the score. The model adds up the scores of all trees`,
};

/** How far a value is from that of all rows, which decides how much its node stands out. */
function weight(tree: Tree) {
  const values = tree.nodes.flatMap((node) => (node.value === null ? [] : [node.value]));
  const middle = values[0] ?? 0;
  const most = Math.max(...values.map((value) => Math.abs(value - middle)), 1e-9);
  return (node: Tree["nodes"][number]) => (node.value === null ? 0 : Math.abs(node.value - middle) / most);
}

/** The trees that the model is made of, one at a time. */
export function TreesTab({ node, version }: { node: string; version: Version }) {
  const { project, query } = useEnvironment();
  const [number, setNumber] = useState(0);
  const [depth, setDepth] = useState(3);
  const found = useQuery({
    ...modelTreeGetOptions({
      path: { project, node, fingerprint: version.snapshot.fingerprint },
      query: { ...query, number, depth },
    }),
    staleTime: Number.POSITIVE_INFINITY,
    placeholderData: keepPreviousData,
    retry: false,
  });
  const total = version.trees;
  return (
    <Plot
      title={total > 1 ? t`Tree ${number + 1} of ${count(total)}` : t`Decision tree`}
      hint={UNITS[found.data?.tree?.unit ?? ""] ?? t`The model is being loaded, which takes a few seconds`}
      action={
        <div className="flex items-center gap-2">
          <Select value={String(depth)} onValueChange={(next) => setDepth(Number(next))}>
            <SelectTrigger size="sm" aria-label={t`Depth`}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {[2, 3, 4, 5, 6, 8].map((levels) => (
                <SelectItem key={levels} value={String(levels)}>
                  <Trans>{levels} levels</Trans>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {total > 1 && (
            <>
              <IconButton
                label={t`The tree before`}
                variant="outline"
                disabled={number === 0}
                onClick={() => setNumber(number - 1)}
              >
                <ChevronLeftIcon />
              </IconButton>
              <IconButton
                label={t`The next tree`}
                variant="outline"
                disabled={number >= total - 1}
                onClick={() => setNumber(number + 1)}
              >
                <ChevronRightIcon />
              </IconButton>
            </>
          )}
        </div>
      }
    >
      <Loaded query={found}>
        {({ tree }) =>
          tree && (
            <div className={found.isPlaceholderData ? "opacity-50" : ""}>
              <TreeView tree={tree} weight={weight(tree)} color="var(--chart-2)" />
              <p className="mt-3 text-xs text-muted-foreground">
                <Trans>
                  The thicker a line, the more rows take it. A dashed node has more below it: show more levels to see
                  it.
                </Trans>
              </p>
            </div>
          )
        }
      </Loaded>
    </Plot>
  );
}
