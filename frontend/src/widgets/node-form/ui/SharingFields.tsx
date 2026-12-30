import { t } from "@lingui/core/macro";
import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import type { FlowNode } from "@/entities/flow";
import { type Diagnostic, projectListOptions, sharedListOptions } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { ago, rows } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";

import { FieldRow } from "./FieldRow";
import { Choice, ColumnsSelect } from "./inputs";

type Props = {
  node: FlowNode;
  set: (name: string) => (value: unknown) => void;
  own: (name: string) => Diagnostic[];
  disabled: boolean | undefined;
};

/** Which dataset of another project this one is. Only what somebody shares with this project can be chosen. */
export function ForeignField({ node, set, own, disabled }: Props) {
  const { path } = useEnvironment();
  const { data } = useQuery(sharedListOptions({ path }));
  const known = data?.datasets ?? [];
  const chosen = known.find((item) => `${item.project}/${item.dataset}` === node.value.dataset);
  const facts = chosen && [
    chosen.description,
    chosen.rows !== null ? rows(chosen.rows) : t`Not built there yet`,
    chosen.built_at && t`built ${ago(chosen.built_at)}`,
  ];
  return (
    <FieldRow
      id={`${node.name}-dataset`}
      label={t`Dataset`}
      required
      hint={
        facts
          ? facts.filter(Boolean).join(" · ")
          : data && !known.length
            ? t`No project shares a dataset with this one. It has to name this project under Shared with, and publish that`
            : t`What prod of the other project holds. It is read there, without a copy`
      }
      errors={own("dataset")}
    >
      <Combobox
        free
        id={`${node.name}-dataset`}
        value={textOf(node.value.dataset)}
        onChange={set("dataset")}
        options={known.map((item) => ({ value: `${item.project}/${item.dataset}`, hint: item.owner }))}
        placeholder="sales/orders"
        disabled={disabled}
      />
    </FieldRow>
  );
}

const NOBODY = "nobody";
const EVERY = "every";
const SOME = "some";

/** Which other projects may read a dataset. It counts once it is published. */
export function SharedField({ node, set, own, disabled }: Props) {
  const { project } = useEnvironment();
  const { data } = useQuery(projectListOptions());
  const { shared } = node.value;
  const names = Array.isArray(shared) ? shared.map(String) : null;
  const errors = own("shared");
  return (
    <FieldRow
      id={`${node.name}-shared`}
      label={t`Shared with`}
      hint={
        shared
          ? t`Whoever can build in such a project gets to see all rows that prod holds. It counts once it is published`
          : t`Other projects can read what prod holds, without a copy`
      }
      errors={errors}
    >
      <Choice
        id={`${node.name}-shared`}
        value={shared === true ? EVERY : names ? SOME : NOBODY}
        options={[
          { value: NOBODY, label: t`No other project` },
          { value: SOME, label: t`Some projects` },
          { value: EVERY, label: t`Every project on this server` },
        ]}
        onChange={(next) => set("shared")(next === EVERY ? true : next === SOME ? [] : undefined)}
        disabled={disabled}
      />
      {names && (
        <ColumnsSelect
          value={names}
          onChange={set("shared")}
          columns={(data?.projects ?? [])
            .filter((item) => item.slug !== project)
            .map((item) => ({ name: item.slug, type: "" }))}
          noun="project"
          disabled={disabled}
        />
      )}
    </FieldRow>
  );
}
