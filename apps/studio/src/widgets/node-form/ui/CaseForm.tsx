import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ArrowUpIcon, PlusIcon, Trash2Icon } from "lucide-react";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { IconButton } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";

import { useStep } from "../model/step";
import { ConditionInput } from "./ConditionInput";
import { FieldRow } from "./FieldRow";
import { GivenInput } from "./GivenInput";
import { TextInput } from "./inputs";

type Branch = { if?: string; then?: unknown };
type Props = { inner: Value; patch: (changes: Value) => void; errors: Diagnostic[] };

/** If, then, else: conditions with the value of each, tried from the top. */
export function CaseForm({ inner, patch, errors }: Props) {
  const { disabled } = useStep();
  const branches = (Array.isArray(inner.when) ? inner.when : []) as Branch[];
  const save = (when: Branch[]) => patch({ when });
  const put = (index: number, changes: Branch) =>
    save(branches.map((branch, at) => (at === index ? { ...branch, ...changes } : branch)));
  const own = (part: string) => errors.filter((item) => item.field.startsWith(`case.${part}`));
  return (
    <>
      <FieldRow id="case-into" label={t`Column that gets the value`} errors={own("into")}>
        <TextInput id="case-into" value={textOf(inner.into)} onCommit={(into) => patch({ into })} disabled={disabled} />
      </FieldRow>
      <FieldRow label={t`Cases`} hint={t`They are tried from the top. The first one that is true gives the value`}>
        <div className="space-y-3">
          {branches.map((branch, index) => {
            const mistakes = own(`when.${index}`);
            return (
              <div key={index} className="space-y-2 rounded-lg border bg-secondary-background p-3">
                <div className="flex h-6 items-center text-sm font-bold">
                  <Trans>Case {index + 1}</Trans>
                  {!disabled && branches.length > 1 && (
                    <div className="ml-auto flex">
                      <IconButton
                        label={t`Try it earlier`}
                        type="button"
                        size="icon-xs"
                        disabled={index === 0}
                        onClick={() => {
                          const next = [...branches];
                          [next[index - 1], next[index]] = [branch, next[index - 1] as Branch];
                          save(next);
                        }}
                      >
                        <ArrowUpIcon />
                      </IconButton>
                      <IconButton
                        label={t`Remove the case`}
                        type="button"
                        size="icon-xs"
                        onClick={() => save(branches.filter((_, at) => at !== index))}
                      >
                        <Trash2Icon />
                      </IconButton>
                    </div>
                  )}
                </div>
                <ConditionInput
                  lead={t`If`}
                  value={textOf(branch.if)}
                  onChange={(text) => put(index, { if: text })}
                  invalid={mistakes.length > 0}
                />
                <div className="flex items-start gap-2">
                  <span className="flex h-9 w-20 shrink-0 items-center px-3 text-sm text-muted-foreground">
                    <Trans>then</Trans>
                  </span>
                  <GivenInput value={branch.then} onChange={(then) => put(index, { then })} />
                </div>
                {mistakes.map((item) => (
                  <p key={item.message} className="text-sm text-destructive-ink" role="alert">
                    {item.message}
                  </p>
                ))}
              </div>
            );
          })}
          {!disabled && (
            <Button type="button" variant="outline" size="sm" onClick={() => save([...branches, { if: "", then: "" }])}>
              <PlusIcon /> <Trans>Add a case</Trans>
            </Button>
          )}
        </div>
      </FieldRow>
      <FieldRow label={t`Otherwise`} errors={own("otherwise")}>
        <GivenInput value={inner.otherwise} onChange={(otherwise) => patch({ otherwise: otherwise ?? undefined })} />
      </FieldRow>
    </>
  );
}
