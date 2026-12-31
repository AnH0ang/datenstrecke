import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { XIcon } from "lucide-react";

import { type LabelSearch, labelsKnown, TRUST } from "@/entities/dataset";
import type { NodeState } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

type Props = { datasets: NodeState[]; filter: LabelSearch; onFilter: (filter: LabelSearch) => void };

/** Stands for a filter that lets everything through, because a value in a list cannot be empty. */
const ALL = "all";

/** Filters by owner, tag and label. Each is there once a dataset of the project has one. */
export function LabelFilters({ datasets, filter, onFilter }: Props) {
  const { owners, tags } = labelsKnown(datasets);
  const labels = (["certified", "deprecated"] as const).filter((trust) =>
    datasets.some((node) => node.trust === trust),
  );
  const facets = [
    {
      name: "owner",
      all: t`Any owner`,
      filter: t`Filter by owner`,
      values: owners.map((value) => ({ value, label: value })),
    },
    { name: "tag", all: t`Any tag`, filter: t`Filter by tag`, values: tags.map((value) => ({ value, label: value })) },
    {
      name: "trust",
      all: t`Any label`,
      filter: t`Filter by label`,
      values: labels.map((value) => ({ value, label: TRUST[value] })),
    },
  ] as const;
  return (
    <>
      {facets
        .filter(({ name, values }) => values.length > 0 || filter[name])
        .map(({ name, all, filter: title, values }) => (
          <Select
            key={name}
            value={filter[name] ?? ALL}
            onValueChange={(value) => {
              const { [name]: _, ...rest } = filter;
              onFilter(value === ALL ? rest : { ...rest, [name]: value });
            }}
          >
            <SelectTrigger aria-label={title} className="max-w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>{all}</SelectItem>
              {values.map(({ value, label }) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
              {/* The address can ask for one that nothing has any more. */}
              {filter[name] && !values.some(({ value }) => value === filter[name]) && (
                <SelectItem value={filter[name]}>{filter[name]}</SelectItem>
              )}
            </SelectContent>
          </Select>
        ))}
      {Object.keys(filter).length > 0 && (
        <Button size="sm" variant="ghost" onClick={() => onFilter({})}>
          <XIcon /> <Trans>Clear</Trans>
        </Button>
      )}
    </>
  );
}
