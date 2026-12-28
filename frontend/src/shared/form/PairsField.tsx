import { PlusIcon, XIcon } from "lucide-react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { useFieldContext } from "./contexts";
import { FieldFrame, type FrameProps } from "./FieldFrame";

type Pair = [name: string, value: string];
type Props = FrameProps & { label: string; add: string };

/** Names with a value each, such as headers. */
export function PairsField({ add, ...frame }: Props) {
  const field = useFieldContext<Pair[] | undefined>();
  const pairs = field.state.value ?? [];
  const change = (at: number, pair: Pair) =>
    field.handleChange(pairs.map((item, index) => (index === at ? pair : item)));
  return (
    <FieldFrame {...frame}>
      <div className="space-y-2">
        {pairs.map(([name, value], index) => (
          <div key={index} className="flex items-center gap-2">
            <Input
              id={index === 0 ? frame.id : undefined}
              aria-label={`${frame.label} ${index + 1}, name`}
              placeholder="Name"
              className="font-mono text-[0.8125rem] md:text-[0.8125rem]"
              value={name}
              onChange={(event) => change(index, [event.target.value, value])}
            />
            <Input
              aria-label={`${frame.label} ${index + 1}, value`}
              placeholder="Value"
              className="font-mono text-[0.8125rem] md:text-[0.8125rem]"
              value={value}
              onChange={(event) => change(index, [name, event.target.value])}
            />
            <Button
              type="button"
              size="icon"
              variant="ghost"
              aria-label="Remove"
              onClick={() => field.handleChange(pairs.filter((_, at) => at !== index))}
            >
              <XIcon />
            </Button>
          </div>
        ))}
        <Button type="button" size="sm" variant="outline" onClick={() => field.handleChange([...pairs, ["", ""]])}>
          <PlusIcon /> {add}
        </Button>
      </div>
    </FieldFrame>
  );
}
