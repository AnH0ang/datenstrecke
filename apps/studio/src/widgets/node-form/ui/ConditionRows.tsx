import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, XIcon } from "lucide-react";
import type { ReactNode } from "react";

import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { type Condition, isGroup, type Term } from "../model/condition";
import { useStep } from "../model/step";
import { ConditionRow } from "./ConditionRow";
import { Choice } from "./inputs";

const EMPTY: Term = { column: "", operator: "eq", values: [] };
/** Groups inside of more groups than this can be read, but nobody is asked to build them. */
const DEEPEST = 2;

type Props = {
  condition: Condition;
  onChange: (condition: Condition) => void;
  /** The word in front of the first row. Without it, the rows are a group, which says at its top how they count. */
  lead?: string;
  /** Takes the group away. */
  onRemove?: () => void;
  /** The places of the groups around it, such as `2.` in the second row. */
  place?: string;
  depth?: number;
  /** What stands beside the buttons that add a row. */
  children?: ReactNode;
};

/** The rows of a condition, of which all must be true, or one. A row can be a group with rows of its own. */
export function ConditionRows({ condition, onChange, lead, onRemove, place = "", depth = 0, children }: Props) {
  const { disabled } = useStep();
  const rows = condition.terms.length ? condition.terms : [EMPTY];
  const save = (terms: Condition["terms"]) => onChange({ ...condition, terms });
  const put = (index: number, row: Term | Condition) => save(rows.map((item, at) => (at === index ? row : item)));
  const remove = (index: number) => {
    // Without rows, there is no group.
    if (rows.length === 1 && onRemove) onRemove();
    else save(rows.filter((_, other) => other !== index));
  };
  const join = (value: string) => onChange({ join: value as Condition["join"], terms: rows });
  const word = (index: number) =>
    index === 1 ? (
      <Choice
        label={t`And, or`}
        className="w-20 shrink-0"
        value={condition.join}
        options={[
          { value: "AND", label: t`and` },
          { value: "OR", label: t`or` },
        ]}
        onChange={join}
        disabled={disabled}
      />
    ) : (
      <span className="flex h-9 w-20 shrink-0 items-center px-3 text-sm text-muted-foreground">
        {index === 0 ? lead : condition.join === "AND" ? t`and` : t`or`}
      </span>
    );
  return (
    <div className="@container w-full space-y-2">
      {lead === undefined && (
        <div className="flex items-center justify-between gap-2">
          <Choice
            label={t`How the conditions of the group count`}
            className="w-36 min-w-0"
            value={condition.join}
            options={[
              { value: "AND", label: t`all of these` },
              { value: "OR", label: t`any of these` },
            ]}
            onChange={join}
            disabled={disabled}
          />
          {!disabled && (
            <IconButton label={t`Remove the group`} type="button" size="icon" onClick={onRemove}>
              <XIcon />
            </IconButton>
          )}
        </div>
      )}
      {rows.map((row, index) =>
        isGroup(row) ? (
          <div
            key={index}
            role="group"
            aria-label={t`Group ${place}${index + 1}`}
            className="flex flex-wrap items-start gap-2 @lg:flex-nowrap"
          >
            {lead !== undefined && word(index)}
            {/* Where there is little room, the box stands below its word. */}
            <div className="min-w-0 flex-[1_1_100%] rounded-md border p-2 @lg:flex-1">
              <ConditionRows
                condition={row}
                onChange={(next) => put(index, next)}
                onRemove={() => remove(index)}
                place={`${place}${index + 1}.`}
                depth={depth + 1}
              />
            </div>
          </div>
        ) : (
          <div
            key={index}
            role="group"
            aria-label={t`Condition ${place}${index + 1}`}
            className="flex flex-wrap items-start gap-2 @lg:flex-nowrap"
          >
            {lead !== undefined && word(index)}
            <ConditionRow term={row} onChange={(term) => put(index, term)} />
            {!disabled && (
              <IconButton label={t`Remove the condition`} type="button" size="icon" onClick={() => remove(index)}>
                <XIcon />
              </IconButton>
            )}
          </div>
        ),
      )}
      {!disabled && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Button type="button" variant="outline" size="sm" onClick={() => save([...rows, EMPTY])}>
            <PlusIcon /> <Trans>Add a condition</Trans>
          </Button>
          {depth < DEEPEST && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                // Inside of AND, only a group with OR says something new, and the other way round.
                save([...rows, { join: condition.join === "AND" ? "OR" : "AND", terms: [EMPTY, EMPTY] }])
              }
            >
              <PlusIcon /> <Trans>Add a group</Trans>
            </Button>
          )}
          {children}
        </div>
      )}
    </div>
  );
}
