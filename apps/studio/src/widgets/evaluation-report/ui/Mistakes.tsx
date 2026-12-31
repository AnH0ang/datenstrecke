import { t } from "@lingui/core/macro";

import type { Report } from "../model/report";
import { Plot } from "./Plot";
import { TreeView } from "./TreeView";

/** A small tree that tells the good predictions from the bad ones. */
export function Mistakes({ report }: { report: Report }) {
  const tree = report.mistakes;
  if (!tree || tree.nodes.length < 2) return null;
  const share = tree.unit === "share";
  const most = Math.max(...tree.nodes.map((node) => node.value ?? 0), 1e-9);
  return (
    <Plot
      title={t`Where the model is wrong`}
      hint={
        share
          ? t`Each branch is a part of the rows, with the share of wrong predictions in it. The darkest one deserves a look`
          : t`Each branch is a part of the rows, with the average size of the error in it. The darkest one deserves a look`
      }
    >
      <TreeView
        tree={tree}
        word={share ? "wrong" : "off"}
        weight={(node) => (node.value ?? 0) / most}
        color="var(--chart-1)"
      />
    </Plot>
  );
}
