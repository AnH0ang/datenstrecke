import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ArrowRightIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { comparisonOptions, type Compared, type Kind, type Rules, RULES, type Side } from "@/entities/comparison";
import type { ComparisonCreateOutput } from "@/shared/api";
import { Ago, Loading, Name, Problem, StatusDot, type Tone } from "@/shared/kit";
import { count, moment, share } from "@/shared/lib/format";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { ColumnTable } from "./ColumnTable";
import { DifferenceRows } from "./DifferenceRows";
import { KeyPicker } from "./KeyPicker";

type Props = {
  compared: Compared | null;
  onClose: () => void;
  /** Other snapshots that either side can be. Without them, the two are fixed. */
  choices?: { sides: Side[]; onChange: (before: Side, after: Side) => void };
};

/** Two snapshots of a table: how many rows are different, in which columns, and which rows. */
export function ComparisonSheet({ compared, onClose, choices }: Props) {
  return (
    <Sheet open={compared !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        className="w-full gap-0 sm:max-w-5xl"
        onOpenAutoFocus={(event) => {
          // The first button would take the focus and open its hint.
          event.preventDefault();
          (event.currentTarget as HTMLElement).focus();
        }}
      >
        {compared && <Comparison key={compared.node} compared={compared} choices={choices} />}
      </SheetContent>
    </Sheet>
  );
}

function Comparison({ compared, choices }: { compared: Compared; choices: Props["choices"] }) {
  const { node, before, after } = compared;
  const [rules, setRules] = useState<Rules>(RULES);
  const { data, error, isFetching } = useQuery({
    ...comparisonOptions(compared, rules),
    placeholderData: keepPreviousData,
  });
  const keys = rules.keys ?? data?.rows?.keys ?? [];
  const both = data?.columns.filter((column) => column.before && column.after).map((column) => column.name) ?? [];
  return (
    <>
      <SheetHeader>
        <SheetTitle>
          <Trans>
            What changed in <Name>{node}</Name>
          </Trans>
        </SheetTitle>
        <SheetDescription asChild>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {choices ? (
              <>
                <Snapshots
                  label={t`Older snapshot`}
                  value={before}
                  sides={choices.sides}
                  onChange={(side) => choices.onChange(side, after)}
                />
                <ArrowRightIcon className="size-4" aria-label={t`compared with`} />
                <Snapshots
                  label={t`Newer snapshot`}
                  value={after}
                  sides={choices.sides}
                  onChange={(side) => choices.onChange(before, side)}
                />
              </>
            ) : (
              <>
                <Built side={before} />
                <ArrowRightIcon className="size-4" aria-label={t`compared with`} />
                <Built side={after} />
              </>
            )}
          </div>
        </SheetDescription>
      </SheetHeader>
      <div className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-6 gap-y-2 border-b bg-secondary-background px-5 py-2 text-sm">
        <div className="flex min-w-0 items-center gap-2">
          <span className="shrink-0 text-muted-foreground">
            <Trans>A row is named by</Trans>
          </span>
          <KeyPicker columns={both} value={keys} onChange={(next) => setRules({ ...rules, keys: next })} />
        </div>
        <Tolerance value={rules.tolerance} onChange={(tolerance) => setRules({ ...rules, tolerance })} />
        {isFetching && data && <Spinner className="size-4" />}
      </div>
      <Problem error={error} blocked={undefined} />
      <div className={cn("min-h-0 flex-1 overflow-y-auto", isFetching && data && "opacity-60")}>
        {data ? (
          <Found
            key={`${before.fingerprint} ${after.fingerprint} ${data.rows?.keys.join()}`}
            compared={compared}
            rules={rules}
            found={data}
          />
        ) : (
          !error && (
            <div className="space-y-4 p-5">
              <p className="text-sm text-muted-foreground">
                <Trans>Comparing the rows of both snapshots…</Trans>
              </p>
              <Loading rows={5} />
            </div>
          )
        )}
      </div>
    </>
  );
}

function Found({ compared, rules, found }: { compared: Compared; rules: Rules; found: ComparisonCreateOutput }) {
  const { rows } = found;
  const [chosen, setChosen] = useState<{ kind: Kind; column: string } | null>(null);
  const first = (["changed", "added", "removed"] as const).find((name) => rows?.[name]) ?? "changed";
  const { kind, column } = chosen ?? { kind: first, column: "" };
  const differ = found.columns.find((item) => item.name === column)?.differ ?? 0;
  return (
    <>
      {rows ? (
        <div className="grid grid-cols-2 gap-3 border-b p-5 sm:grid-cols-4">
          <Tile
            tone="warning"
            title={t`Changed`}
            rows={rows.changed}
            of={rows.both}
            hint={t`of the rows in both`}
            chosen={kind === "changed"}
            onChoose={() => setChosen({ kind: "changed", column: "" })}
          />
          <Tile
            tone="success"
            title={t`Added`}
            rows={rows.added}
            of={found.after}
            hint={t`of the rows now`}
            chosen={kind === "added"}
            onChoose={() => setChosen({ kind: "added", column: "" })}
          />
          <Tile
            tone="destructive"
            title={t`Removed`}
            rows={rows.removed}
            of={found.before}
            hint={t`of the rows before`}
            chosen={kind === "removed"}
            onChoose={() => setChosen({ kind: "removed", column: "" })}
          />
          <Tile
            tone="neutral"
            title={t`The same`}
            rows={rows.both - rows.changed}
            of={rows.both}
            hint={t`of the rows in both`}
          />
        </div>
      ) : (
        <p className="border-b px-5 py-4 text-sm text-muted-foreground">
          <Trans>
            {count(found.before)} rows before, {count(found.after)} now. Nothing is known that names a row, so only the
            columns are compared. Choose the columns that name a row, such as an id, to compare the rows as well.
          </Trans>
        </p>
      )}
      <ColumnTable
        found={found}
        chosen={column}
        onChoose={(name) => setChosen({ kind: "changed", column: name === column ? "" : name })}
      />
      {rows && (
        <DifferenceRows
          compared={compared}
          rules={rules}
          keys={rows.keys}
          kind={kind}
          column={column}
          onColumn={(name) => setChosen({ kind: "changed", column: name })}
          total={column ? differ : rows[kind]}
        />
      )}
    </>
  );
}

type TileProps = {
  tone: Tone;
  title: string;
  rows: number;
  of: number;
  hint: string;
  chosen?: boolean;
  onChoose?: () => void;
};

/** One number of the comparison. A click shows its rows. */
function Tile({ tone, title, rows, of, hint, chosen, onChoose }: TileProps) {
  const content: ReactNode = (
    <>
      <span className="flex items-center gap-2 text-sm font-bold">
        <StatusDot tone={tone} /> {title}
      </span>
      <span className="mt-1 block text-2xl font-extrabold tabular-nums">{count(rows)}</span>
      <span className={cn("block text-xs", !chosen && "text-muted-foreground")}>
        {share(rows, of)} {hint}
      </span>
    </>
  );
  const look = "rounded-lg border bg-card px-4 py-3 text-left";
  if (!onChoose) return <div className={look}>{content}</div>;
  return (
    <button
      type="button"
      aria-pressed={chosen}
      disabled={!rows}
      className={cn(look, "enabled:hover:bg-accent disabled:cursor-default aria-pressed:enabled:on-main")}
      onClick={onChoose}
    >
      {content}
    </button>
  );
}

const Built = ({ side }: { side: Side }) => (
  <span>
    <Trans>
      <span className="font-mono text-[0.8125rem] text-foreground">{side.environment}</span>, built{" "}
      <Ago at={side.built_at} />
    </Trans>
  </span>
);

function Snapshots({
  label,
  value,
  sides,
  onChange,
}: {
  label: string;
  value: Side;
  sides: Side[];
  onChange: (side: Side) => void;
}) {
  return (
    <Select
      value={value.fingerprint}
      onValueChange={(next) => onChange(sides.find((side) => side.fingerprint === next) ?? value)}
    >
      <SelectTrigger size="sm" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {sides.map((side) => (
          <SelectItem key={side.fingerprint} value={side.fingerprint}>
            {moment(side.built_at)}
            <span className="font-mono text-xs opacity-70">{side.fingerprint}</span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** How far apart numbers may be. It counts once the field is left. */
function Tolerance({ value, onChange }: { value: number; onChange: (tolerance: number) => void }) {
  const [text, setText] = useState(String(value));
  const settle = () => {
    const next = Number(text);
    if (Number.isFinite(next) && next >= 0 && text.trim() !== "") {
      if (next !== value) onChange(next);
    } else setText(String(value));
  };
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        settle();
      }}
    >
      <Label htmlFor="tolerance" className="font-normal text-muted-foreground">
        <Trans>Decimal numbers may differ by</Trans>
      </Label>
      <Input
        id="tolerance"
        className="h-8 w-24 font-mono text-[0.8125rem]"
        inputMode="decimal"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onBlur={settle}
      />
    </form>
  );
}
