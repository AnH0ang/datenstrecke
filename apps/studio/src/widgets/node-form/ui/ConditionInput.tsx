import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMemo, useState } from "react";

import { Button } from "@datenstrecke/ui/components/button";

import { type Condition, conditionRead, conditionWrite, isGroup } from "../model/condition";
import { useStep } from "../model/step";
import { ConditionRows } from "./ConditionRows";
import { ExpressionInput } from "./ExpressionInput";

/** Whether some row counts from the date of the run. */
const isRelative = ({ terms }: Condition): boolean =>
  terms.some((row) => (isGroup(row) ? isRelative(row) : row.operator === "last" || row.operator === "this"));

type Props = {
  value: string;
  onChange: (value: string) => void;
  /** The word in front of the first row. */
  lead?: string;
  id?: string | undefined;
  invalid?: boolean | undefined;
};

/**
 * A condition in rows of column, operator and value. The flow file holds the expression that they stand for,
 * so one that says more than rows can show is edited as text.
 */
export function ConditionInput({ value, onChange, lead = t`Where`, id, invalid }: Props) {
  const { columns, variables, disabled } = useStep();
  const read = useMemo(() => conditionRead(value), [value]);
  const [typing, setTyping] = useState(false);
  /** Rows that are not finished stand only here. They count as long as the text is the one that they gave. */
  const [draft, setDraft] = useState<{ condition: Condition; text: string } | null>(null);

  if (typing || !read)
    return (
      <div className="w-full space-y-2">
        <ExpressionInput
          id={id}
          label={t`Condition`}
          value={value}
          onChange={(text) => {
            // It stays a text while somebody types, also once rows could show it.
            setTyping(true);
            onChange(text);
          }}
          columns={columns}
          variables={variables}
          placeholder="amount > 100 AND kind = 'purchase'"
          invalid={invalid}
          disabled={disabled}
        />
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-muted-foreground"
          disabled={!read}
          onClick={() => setTyping(false)}
        >
          {read ? t`Edit it in rows instead` : t`This says more than rows can show`}
        </Button>
      </div>
    );

  const condition = draft?.text === value ? draft.condition : read;
  const save = (next: Condition) => {
    const text = conditionWrite(next);
    setDraft({ condition: next, text });
    if (text !== value) onChange(text);
  };
  return (
    <div className="w-full space-y-2" id={id}>
      <ConditionRows condition={condition} onChange={save} lead={lead}>
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-muted-foreground"
          onClick={() => setTyping(true)}
        >
          <Trans>Write an expression instead</Trans>
        </Button>
      </ConditionRows>
      {isRelative(condition) && (
        <p className="text-sm text-muted-foreground">
          <Trans>The time counts back from the date of the run, not from today.</Trans>
        </p>
      )}
    </div>
  );
}
