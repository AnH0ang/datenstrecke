import { PlusIcon, Trash2Icon } from "lucide-react";

import type { Value } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Button } from "@/shared/ui/button";

import type { ColumnInfo } from "../model/context";
import { ExpressionInput } from "./ExpressionInput";
import { TextInput, valueParse, valueShow } from "./inputs";

type Props = {
  value: unknown;
  set: (value: unknown) => void;
  columns: ColumnInfo[];
  variables: string[];
  disabled?: boolean | undefined;
  id: string;
};

/** What the model adds, so that a rule can look at it. */
const ADDED: ColumnInfo[] = [
  { name: "prediction", type: "from the model" },
  { name: "probability", type: "from the model" },
];

/** Rules that count more than the model. The first one that is true for a row decides. */
export function OverridesField({ value, set, columns, variables, disabled, id }: Props) {
  const rules = Array.isArray(value) ? (value as Value[]) : [];
  const change = (index: number, next: Value) => set(rules.map((rule, at) => (at === index ? next : rule)));
  return (
    <div className="space-y-3">
      {rules.map((rule, index) => (
        <div key={index} className="space-y-2 rounded-lg border bg-secondary-background p-3">
          <div className="flex items-center justify-between text-sm font-bold">
            Rule {index + 1}
            {!disabled && (
              <IconButton
                type="button"
                label={`Remove rule ${index + 1}`}
                onClick={() => set(rules.length > 1 ? rules.filter((_, at) => at !== index) : undefined)}
              >
                <Trash2Icon />
              </IconButton>
            )}
          </div>
          <ExpressionInput
            value={textOf(rule.when)}
            onChange={(when) => change(index, { ...rule, when })}
            columns={[...ADDED, ...columns]}
            variables={variables}
            placeholder="age < 18 AND prediction"
            disabled={disabled}
          />
          <div className="flex items-center gap-2 text-sm">
            <span className="shrink-0">say</span>
            <TextInput
              value={valueShow(rule.prediction)}
              onCommit={(next) => change(index, { ...rule, prediction: valueParse(next) })}
              aria-label="Prediction"
              placeholder="false"
              disabled={disabled}
            />
            <TextInput
              value={textOf(rule.name)}
              onCommit={(name) => {
                const { name: _, ...rest } = rule;
                change(index, name ? { ...rest, name } : rest);
              }}
              aria-label="Name of the rule"
              placeholder="name, such as minors"
              disabled={disabled}
            />
          </div>
        </div>
      ))}
      {!disabled && (
        <Button
          id={id}
          type="button"
          variant="outline"
          size="sm"
          onClick={() => set([...rules, { when: "", prediction: false }])}
        >
          <PlusIcon /> Add a rule
        </Button>
      )}
    </div>
  );
}
