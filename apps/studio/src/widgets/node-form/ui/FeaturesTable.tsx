/** One line per column: whether the model learns from it, and how it becomes a number. */
import { plural, t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ChevronDownIcon, RotateCcwIcon, SearchIcon, TableColumnsSplitIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { type FlowNode, nodeSet, useCheck, useFlowDocument, type Value } from "@/entities/flow";
import { EmptyState, IconButton } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@datenstrecke/ui/components/dialog";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { Toggle } from "@datenstrecke/ui/components/toggle";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import type { ColumnInfo } from "../model/context";
import { UNLABELED } from "../model/field";
import {
  cyclesOf,
  ENCODINGS,
  ENCODINGS_UNLABELED,
  type Feature,
  featuresOf,
  featuresUse,
  isScaled,
  type Kind,
  KINDS,
  missingOf,
  type Option,
  PARTS,
  partsOf,
  partsShow,
  partsUsual,
  scalesOf,
  USUAL,
  type Way,
  wayChange,
  WORDS,
} from "../model/features";
import { TextInput, valueParse, valueShow } from "./inputs";

type Props = {
  node: FlowNode;
  columns: ColumnInfo[];
  /** Whether the algorithm needs numbers of the same size. Several algorithms leave it open. */
  scaled: boolean | undefined;
  disabled?: boolean | undefined;
};
const SHOWN = { all: t`All`, used: t`Used`, changed: t`Changed` };

/** What is set, and the way to the table with all of it. */
export function FeaturesTable({ node, columns, scaled, disabled }: Props) {
  const features = featuresOf(node.value, columns);
  const used = features.filter((item) => item.used).length;
  const changed = features.filter((item) => Object.keys(item.way).length);
  if (!features.length)
    return (
      <p className="text-sm text-muted-foreground">
        <Trans>The columns show up once a dataset is connected and checked.</Trans>
      </p>
    );
  return (
    <div className="space-y-2">
      <p className="text-sm">
        {changed.length
          ? t`Used: ${used} of ${plural(features.length, { one: "# column", other: "# columns" })}, ${plural(changed.length, { one: "# with settings of its own", other: "# with settings of their own" })}`
          : t`Used: ${used} of ${plural(features.length, { one: "# column", other: "# columns" })}, all as usual`}
      </p>
      {changed.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {changed.slice(0, 8).map((item) => (
            <Badge key={item.name} variant="secondary" className="font-mono font-normal">
              {item.name}
            </Badge>
          ))}
          {changed.length > 8 && (
            <Badge variant="outline">
              <Trans>{changed.length - 8} more</Trans>
            </Badge>
          )}
        </div>
      )}
      <Dialog>
        <DialogTrigger asChild>
          <Button type="button" variant="outline" size="sm">
            <TableColumnsSplitIcon /> {disabled ? t`Show every column` : t`Set up every column`}
          </Button>
        </DialogTrigger>
        <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-6xl">
          <DialogHeader>
            <DialogTitle>
              <Trans>The features of {node.name}</Trans>
            </DialogTitle>
            <DialogDescription>
              <Trans>
                What the model learns from, and how each column becomes a number. What is bold is set here, and
                everything else happens by itself.
              </Trans>
            </DialogDescription>
          </DialogHeader>
          <FeaturesList node={node} features={features} scaled={scaled} disabled={disabled} />
          <DialogFooter className="flex-row items-center">
            <span className="mr-auto text-sm text-muted-foreground tabular-nums">
              <Trans>
                {used} of <Plural value={features.length} one="# column" other="# columns" /> used
              </Trans>
            </span>
            <DialogClose asChild>
              <Button type="button">
                <Trans>Done</Trans>
              </Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function FeaturesList({ node, features, scaled, disabled }: Omit<Props, "columns"> & { features: Feature[] }) {
  const edit = useFlowDocument((state) => state.edit);
  const { data } = useCheck();
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState<string>("all");
  const change = (fields: Value) =>
    edit(
      (files) =>
        Object.entries(fields).reduce((result, [name, value]) => nodeSet(result, node.name, [name], value), files),
      `${node.name}.prepare`,
    );
  const use = (names: string[], on: boolean) => change(featuresUse(node.value, features, names, on));
  const set = (feature: Feature, next: Way | undefined) => {
    const { [feature.name]: _, ...others } = (node.value.prepare ?? {}) as Record<string, Way>;
    const ways = next ? { ...(node.value.prepare as Value | undefined), [feature.name]: next } : others;
    change({ prepare: Object.keys(ways).length ? ways : undefined });
  };
  const errorOf = (name: string) =>
    data?.diagnostics.find(
      (item) => item.node === node.name && `${item.field}.`.startsWith(`prepare.${name}.`) && item.severity === "error",
    )?.message;
  const changed = features.filter((item) => Object.keys(item.way).length).length;
  const rows = features.filter(
    (item) =>
      item.name.toLowerCase().includes(search.trim().toLowerCase()) &&
      (shown === "all" || (shown === "used" ? item.used : Object.keys(item.way).length > 0)),
  );
  const open = rows.filter((item) => !item.reason);
  const on = open.filter((item) => item.used).length;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="h-8 w-full sm:w-64">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={t`Find a column`}
            aria-label={t`Find a column`}
          />
        </InputGroup>
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          value={shown}
          onValueChange={(next) => next && setShown(next)}
          aria-label={t`Which columns are shown`}
        >
          {Object.entries(SHOWN).map(([value, label]) => (
            <ToggleGroupItem key={value} value={value}>
              {label}
              {value === "changed" && changed > 0 && <span className="tabular-nums"> {changed}</span>}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      {rows.length === 0 ? (
        <EmptyState icon={TableColumnsSplitIcon} title={t`No such column`}>
          {shown === "changed" && !search ? t`Every column is prepared as usual.` : t`Search for something else.`}
        </EmptyState>
      ) : (
        <div className="min-h-0 flex-1 overflow-auto rounded-lg border">
          <table className="w-full text-sm">
            <TableHeader className="sticky top-0 z-20">
              <TableRow>
                <TableHead className="sticky left-0 z-10 bg-secondary first:pl-3">
                  <span className="flex items-center gap-3">
                    <Checkbox
                      checked={on === 0 ? false : on === open.length ? true : "indeterminate"}
                      onCheckedChange={() =>
                        use(
                          open.map((item) => item.name),
                          on < open.length,
                        )
                      }
                      disabled={disabled || !open.length}
                      aria-label={t`Use every column that is shown`}
                    />
                    <Trans>Column</Trans>
                  </span>
                </TableHead>
                <TableHead>
                  <Trans>Read as</Trans>
                </TableHead>
                <TableHead>
                  <Trans>Missing values</Trans>
                </TableHead>
                <TableHead>
                  <Trans>Becomes</Trans>
                </TableHead>
                <TableHead>
                  <Trans>Scale</Trans>
                </TableHead>
                <TableHead>
                  <span className="sr-only">
                    <Trans>Reset</Trans>
                  </span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((item) => (
                <FeatureRow
                  key={item.name}
                  feature={item}
                  scaled={scaled}
                  encodings={UNLABELED.has(node.type) ? ENCODINGS_UNLABELED : ENCODINGS}
                  error={errorOf(item.name)}
                  use={(next) => use([item.name], next)}
                  set={(next) => set(item, next)}
                  disabled={disabled}
                />
              ))}
            </TableBody>
          </table>
        </div>
      )}
    </>
  );
}

type RowProps = {
  feature: Feature;
  scaled: boolean | undefined;
  /** What a category can become. */
  encodings: Option[];
  error: string | undefined;
  use: (on: boolean) => void;
  set: (way: Way | undefined) => void;
  disabled?: boolean | undefined;
};

function FeatureRow({ feature, scaled, encodings, error, use, set, disabled }: RowProps) {
  const { name, type, kind, kinds, way, used, reason } = feature;
  const change = (part: Partial<Record<keyof Way, unknown>>) => set(wayChange(way, part));
  const own = Object.keys(way).length > 0;
  const off = Boolean(disabled) || !used;
  const cell = { disabled: off, name };
  return (
    <TableRow className={cn("group/row", !used && "text-muted-foreground")}>
      <TableCell className="sticky left-0 z-10 bg-background transition-colors group-hover/row:bg-accent group-has-aria-expanded/row:bg-accent first:pl-3">
        <span className="flex items-center gap-3">
          <Checkbox
            checked={used}
            onCheckedChange={(next) => use(next === true)}
            disabled={Boolean(disabled) || Boolean(reason)}
            aria-label={t`Use ${name}`}
          />
          <span className="min-w-0">
            <span className="block max-w-32 truncate font-mono text-[0.8125rem] sm:max-w-40" title={name}>
              {name}
            </span>
            <span className="block max-w-32 truncate text-xs text-muted-foreground sm:max-w-40" title={reason ?? type}>
              {reason ?? type.replace(/\(.*/, "")}
            </span>
          </span>
        </span>
        {error && <span className="mt-1 block max-w-72 text-xs whitespace-normal text-destructive-ink">{error}</span>}
      </TableCell>
      <TableCell>
        {used && kinds.length > 1 && (
          <Pick
            {...cell}
            label={t`Read as`}
            value={way.kind}
            options={kinds.map((item, index) => ({ value: index ? item : USUAL, label: KINDS[item] }))}
            onChange={(next) => change({ kind: next })}
            className="min-w-30"
          />
        )}
        {used && kinds.length === 1 && <Plain>{KINDS[kind]}</Plain>}
      </TableCell>
      <TableCell>{used && <Missing {...cell} kind={kind} way={way} change={change} />}</TableCell>
      <TableCell>
        {used && (
          <Becomes {...cell} kind={kind} type={type} way={way} scaled={scaled} encodings={encodings} change={change} />
        )}
      </TableCell>
      <TableCell>
        {used && isScaled(kind, way) && (
          <Pick
            {...cell}
            label={t`Scale`}
            value={way.scale}
            options={scalesOf(scaled)}
            onChange={(next) => change({ scale: next })}
            className="min-w-46"
          />
        )}
      </TableCell>
      <TableCell>
        {/* The place stays free, so that nothing moves when the first setting is made. */}
        <span className={cn("flex", !own && "invisible")}>
          <IconButton
            type="button"
            label={t`Prepare ${name} as usual`}
            onClick={() => set(undefined)}
            disabled={disabled || !own}
          >
            <RotateCcwIcon />
          </IconButton>
        </span>
      </TableCell>
    </TableRow>
  );
}

const Plain = ({ children }: { children: ReactNode }) => <span className="px-3 text-muted-foreground">{children}</span>;

type CellProps = { name: string; disabled: boolean };
type PartProps = CellProps & {
  kind: Kind;
  way: Way;
  change: (part: Partial<Record<keyof Way, unknown>>) => void;
};

/**
 * One of a few values. What happens without a choice is gray, and stands first in the list. `className` has the least
 * width, which lines up the rows. The field is wider when its text needs that, as in another font or density.
 */
function Pick({
  name,
  label,
  value,
  options,
  onChange,
  disabled,
  className,
}: CellProps & {
  label: string;
  value: string | undefined;
  options: Option[];
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <Select value={value ?? USUAL} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger
        size="sm"
        aria-label={`${label}: ${name}`}
        className={cn(className, value === undefined ? "text-muted-foreground" : "font-bold")}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function Missing({ kind, way, change, ...cell }: PartProps) {
  if (kind === "text")
    return (
      <Plain>
        <Trans>No words</Trans>
      </Plain>
    );
  return (
    <span className="flex items-center gap-1.5">
      <Pick
        {...cell}
        label={t`Missing values`}
        value={way.missing}
        options={missingOf(kind)}
        onChange={(next) =>
          change({ missing: next, ...(next === "constant" ? { fill: kind === "number" ? 0 : "missing" } : {}) })
        }
        className={way.missing === "constant" ? "min-w-30" : kind === "category" ? "min-w-44" : "min-w-38"}
      />
      {way.missing === "constant" && (
        <TextInput
          value={valueShow(way.fill)}
          onCommit={(next) => change({ fill: kind === "number" ? valueParse(next) : next })}
          className={cn("h-8", kind === "number" ? "w-18" : "w-26")}
          aria-label={t`Value for a missing ${cell.name}`}
          disabled={cell.disabled}
        />
      )}
      {kind !== "category" && (
        <Toggle
          size="sm"
          variant="outline"
          pressed={way.flag ?? false}
          onPressedChange={(on) => change({ flag: on })}
          disabled={cell.disabled}
          aria-label={t`Say whether ${cell.name} was missing`}
          title={t`Adds a column that says whether the value was missing`}
          className="px-2 text-xs font-normal"
        >
          <Trans>Flag</Trans>
        </Toggle>
      )}
    </span>
  );
}

/** What the model gets in the place of the column. */
function Becomes({
  kind,
  type,
  way,
  scaled,
  encodings,
  change,
  ...cell
}: PartProps & { type: string; scaled: boolean | undefined; encodings: Option[] }) {
  if (kind === "number")
    return (
      <Plain>
        <Trans>The number</Trans>
      </Plain>
    );
  if (kind === "category")
    return (
      <Pick
        {...cell}
        label={t`Becomes`}
        value={way.encode}
        options={encodings}
        onChange={(next) => change({ encode: next })}
        className="min-w-56"
      />
    );
  if (kind === "text")
    return (
      <span className="flex items-center gap-2">
        <TextInput
          type="number"
          value={valueShow(way.words ?? WORDS)}
          onCommit={(next) => change({ words: Number(next) === WORDS ? undefined : Number(next) || undefined })}
          className={cn("h-8 w-20", way.words === undefined ? "text-muted-foreground" : "font-bold")}
          aria-label={t`Words of ${cell.name}`}
          disabled={cell.disabled}
        />
        <span className="text-muted-foreground">
          <Trans>words, a column for each</Trans>
        </span>
      </span>
    );
  return <Parts type={type} way={way} scaled={scaled} change={change} {...cell} />;
}

/** Which parts of a date the model gets, as numbers and as places on a circle. */
function Parts({
  type,
  way,
  scaled,
  change,
  name,
  disabled,
}: Omit<PartProps, "kind"> & { type: string; scaled: boolean | undefined }) {
  const own = way.parts !== undefined || way.cycles !== undefined;
  const usual = partsUsual(type, scaled);
  const { parts = [], cycles = [] } = own ? way : usual;
  const toggle = (field: "parts" | "cycles", part: string, on: boolean) => {
    const known = field === "parts" ? partsOf(type) : cyclesOf(type);
    const before = field === "parts" ? parts : cycles;
    const next = known.filter((item) => (item === part ? on : before.includes(item)));
    change({ parts, cycles, [field]: next });
  };
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={disabled}
          aria-label={t`Parts of ${name}`}
          title={partsShow({ parts, cycles })}
          className={cn("w-56 justify-between shadow-none", !own && "font-normal text-muted-foreground")}
        >
          <span className="truncate">{partsShow({ parts, cycles })}</span>
          <ChevronDownIcon className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 p-0">
        <div className="grid max-h-80 grid-cols-[1fr_auto_auto] items-center gap-x-5 gap-y-2 overflow-auto p-3 text-sm">
          <span className="text-xs text-muted-foreground">
            <Trans>Part</Trans>
          </span>
          <span className="text-xs text-muted-foreground">
            <Trans>Number</Trans>
          </span>
          <span className="text-xs text-muted-foreground">
            <Trans>Circle</Trans>
          </span>
          {partsOf(type).map((part) => (
            <Part
              key={part}
              label={textOf(PARTS[part])}
              number={parts.includes(part)}
              circle={cyclesOf(type).includes(part) ? cycles.includes(part) : undefined}
              toggle={(field, on) => toggle(field, part, on)}
            />
          ))}
        </div>
        <p className="border-t border-border/20 p-3 text-xs text-muted-foreground">
          <Trans>
            On a circle, December is next to January (sine and cosine). That helps linear models, neighbors and neural
            networks. Trees are fine with numbers.
          </Trans>
        </p>
        {own && (
          <div className="border-t border-border/20 p-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => change({ parts: undefined, cycles: undefined })}
            >
              <RotateCcwIcon /> <Trans>The usual parts</Trans>
            </Button>
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}

function Part({
  label,
  number,
  circle,
  toggle,
}: {
  label: string;
  number: boolean;
  /** Undefined for a part that never starts again. */
  circle: boolean | undefined;
  toggle: (field: "parts" | "cycles", on: boolean) => void;
}) {
  return (
    <>
      <span>{label}</span>
      <Checkbox
        checked={number}
        onCheckedChange={(on) => toggle("parts", on === true)}
        aria-label={t`${label} as a number`}
        className="justify-self-center"
      />
      {circle === undefined ? (
        <span />
      ) : (
        <Checkbox
          checked={circle}
          onCheckedChange={(on) => toggle("cycles", on === true)}
          aria-label={t`${label} as a circle`}
          className="justify-self-center"
        />
      )}
    </>
  );
}
