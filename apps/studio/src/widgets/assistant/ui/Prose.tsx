import { memo } from "react";

import type { FlowGraph } from "@/entities/flow";
import { Markdown } from "@/shared/kit";

export type Pick = (name: string) => void;

/** Text with names of nodes in backticks. A click on one selects it on the canvas. */
export const Prose = memo(function Prose({ text, graph, onPick }: { text: string; graph: FlowGraph; onPick: Pick }) {
  return (
    <Markdown
      text={text}
      name={(name) =>
        graph.byName[name] && (
          <button
            type="button"
            className="font-mono text-[0.8125rem] font-bold hover:underline"
            onClick={() => onPick(name)}
          >
            {name}
          </button>
        )
      }
    />
  );
});
