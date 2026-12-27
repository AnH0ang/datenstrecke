import { Card } from "@datenstrecke/ui/components/card";

import type { Edit, Line } from "../plans";

const TAGS = { "+": "ins", "-": "del", " ": "span" } as const;
const FILLS = { "+": "bg-success/25", "-": "bg-destructive/35", " ": "" };

function DiffLine({ line: [sign, text] }: { line: Line }) {
  const Tag = TAGS[sign];
  return (
    <Tag className={`block pr-4 pl-4 no-underline ${FILLS[sign]}`}>
      <span aria-hidden={sign === " "}>{sign} </span>
      {text}
      {"\n"}
    </Tag>
  );
}

export function Diff({ file, diff }: Pick<Edit, "file" | "diff">) {
  return (
    <Card className="gap-0 overflow-hidden py-0 font-mono text-[0.8125rem] shadow-none">
      <p className="border-b bg-secondary px-4 py-2 leading-normal font-semibold">{file}</p>
      <pre className="min-h-[6.5em] overflow-x-auto py-2.5 leading-[1.75]">
        <code className="block w-max min-w-full">
          {diff.map((line) => (
            <DiffLine key={line.join()} line={line} />
          ))}
        </code>
      </pre>
    </Card>
  );
}
