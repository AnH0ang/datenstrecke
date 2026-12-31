import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";

import { labelsKnown, TRUST } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import type { FlowNode } from "@/entities/flow";
import { type Diagnostic, nodeListOptions } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@datenstrecke/ui/components/accordion";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";

import { FieldRow } from "./FieldRow";
import { Choice, ColumnsSelect, DataSelect } from "./inputs";
import { SetCount } from "./TrainFields";

const FIELDS = ["owner", "tags", "trust", "instead", "max_age"];
/** Stands in a list of values for a setting that is not there. */
const NONE = "none";

type Props = {
  node: FlowNode;
  set: (name: string) => (value: unknown) => void;
  own: (name: string) => Diagnostic[];
  disabled: boolean | undefined;
};

/** Who answers for a dataset, how it is found, and what others can count on. None of it changes a build. */
export function LabelFields({ node, set, own, disabled }: Props) {
  const { path, query, allowed } = useEnvironment();
  const { data } = useQuery({ ...nodeListOptions({ path, query }), enabled: !allowed("dataset:read") });
  const known = labelsKnown(data?.nodes ?? []);
  const { value } = node;
  const tags = Array.isArray(value.tags) ? value.tags.map(String) : [];
  const count = FIELDS.filter((name) => value[name] !== undefined).length;
  const id = (name: string) => `${node.name}-${name}`;
  return (
    <Accordion type="multiple" defaultValue={FIELDS.some((name) => own(name).length) ? ["labels"] : []}>
      <AccordionItem value="labels" className="border-b-0">
        <AccordionTrigger className="py-0 text-muted-foreground">
          <span>
            <Trans>Owner, tags, label and age</Trans>
            <SetCount count={count} />
          </span>
        </AccordionTrigger>
        <AccordionContent className="pb-0">
          <FieldGroup className="gap-5 pt-4">
            <FieldRow id={id("owner")} label={t`Owner`} hint={t`Who answers for it`} errors={own("owner")}>
              <Combobox
                free
                mono={false}
                id={id("owner")}
                value={textOf(value.owner)}
                onChange={(next) => set("owner")(next === value.owner ? undefined : next)}
                options={known.owners.map((owner) => ({ value: owner }))}
                placeholder={t`A person, a team or an address`}
                disabled={disabled}
              />
            </FieldRow>
            <FieldRow label={t`Tags`} errors={own("tags")}>
              <ColumnsSelect
                value={tags}
                onChange={(next) => set("tags")(next.length ? next : undefined)}
                columns={known.tags.map((name) => ({ name, type: "" }))}
                noun="tag"
                disabled={disabled}
              />
            </FieldRow>
            <FieldRow
              id={id("trust")}
              label={t`Label`}
              hint={t`Whether others should build on it`}
              errors={own("trust")}
            >
              <Choice
                id={id("trust")}
                value={textOf(value.trust, NONE)}
                options={Object.entries(TRUST).map(([name, label]) => ({ value: name || NONE, label }))}
                onChange={(next) => {
                  if (next !== "deprecated" && value.instead !== undefined) set("instead")(undefined);
                  set("trust")(next === NONE ? undefined : next);
                }}
                disabled={disabled}
              />
            </FieldRow>
            {value.trust === "deprecated" && (
              <FieldRow
                id={id("instead")}
                label={t`Use instead`}
                hint={t`What reads this dataset is told to use it`}
                errors={own("instead")}
              >
                <DataSelect
                  id={id("instead")}
                  value={textOf(value.instead)}
                  onChange={(next) => set("instead")(next === value.instead ? undefined : next)}
                  except={[node.name]}
                  disabled={disabled}
                />
              </FieldRow>
            )}
            <FieldRow
              id={id("max_age")}
              label={t`Highest age`}
              hint={t`How old its snapshot in prod may get. A notification can tell when it is older`}
              errors={own("max_age")}
            >
              <Input
                id={id("max_age")}
                value={textOf(value.max_age)}
                onChange={(event) => set("max_age")(event.target.value.trim() || undefined)}
                placeholder="26h"
                disabled={disabled}
              />
            </FieldRow>
          </FieldGroup>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}
