import { t } from "@lingui/core/macro";

import { textOf } from "@/shared/lib/text";

import { useStep } from "../model/step";
import { ExpressionInput } from "./ExpressionInput";
import { Choice, TextInput, valueParse, valueShow } from "./inputs";

/** What a row gets: a fixed value, one that an expression computes, or none. */
export function GivenInput({
  value,
  onChange,
  nothing = "nothing",
}: {
  value: unknown;
  onChange: (value: unknown) => void;
  /** What it means when there is no value. */
  nothing?: string;
}) {
  const { columns, variables, disabled } = useStep();
  const computed = typeof value === "object" && value !== null ? textOf((value as { expr?: unknown }).expr) : null;
  const kind = value === null || value === undefined ? "none" : computed === null ? "value" : "expression";
  return (
    <div className="flex w-full min-w-0 items-start gap-2">
      <Choice
        className="w-40 shrink-0"
        value={kind}
        options={[
          { value: "value", label: t`the value` },
          { value: "expression", label: t`an expression` },
          { value: "none", label: nothing },
        ]}
        onChange={(next) => onChange(next === "none" ? null : next === "value" ? "" : { expr: "" })}
        disabled={disabled}
      />
      {kind === "value" && (
        <TextInput
          value={valueShow(value)}
          onCommit={(next) => onChange(valueParse(next))}
          placeholder="high"
          aria-label={t`Value`}
          disabled={disabled}
        />
      )}
      {kind === "expression" && (
        <ExpressionInput
          value={computed ?? ""}
          onChange={(expr) => onChange({ expr })}
          columns={columns}
          variables={variables}
          placeholder="amount * 2"
          disabled={disabled}
        />
      )}
    </div>
  );
}
