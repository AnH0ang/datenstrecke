import type { Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";

import { type ColumnInfo, isLike, isNumber, isTime } from "../model/context";
import { Choice, ColumnSelect, Rows, TextInput, valueParse, valueShow } from "./inputs";

type Matching = { column: string; is: string; to: string | string[]; tolerance?: unknown };

const OPERATORS = [
  { value: "less", label: "is less than" },
  { value: "at_most", label: "is at most" },
  { value: "greater", label: "is greater than" },
  { value: "at_least", label: "is at least" },
  { value: "between", label: "is between" },
  { value: "within", label: "is close to" },
];
const TIMES: Record<string, string> = {
  less: "is before",
  at_most: "is on or before",
  greater: "is after",
  at_least: "is on or after",
};

type Props = {
  value: unknown;
  onChange: (value: Matching[]) => void;
  columns: ColumnInfo[];
  /** The columns of the table that is joined. */
  other: ColumnInfo[];
  disabled?: boolean | undefined;
};

/** What must be true of two rows besides equal keys: a column here, how it compares, and a column there. */
export function JoinConditions({ value, onChange, columns, other, disabled }: Props) {
  const conditions = (Array.isArray(value) ? value : []) as (Value & Partial<Matching>)[];
  const ordered = columns.find((column) => isTime(column.type)) ?? columns.find((column) => isNumber(column.type));
  return (
    <Rows<Matching>
      entries={conditions.map((item) => [
        "",
        { ...item, column: textOf(item.column), is: textOf(item.is), to: item.to ?? "" } as Matching,
      ])}
      onChange={(next) => onChange(next.map(([, item]) => item))}
      add="Add a condition"
      fresh={() => ["", { column: ordered?.name ?? "", is: "at_least", to: "" }]}
      disabled={disabled}
      row={([, item], update, index) => {
        const type = columns.find((column) => column.name === item.column)?.type ?? "";
        const put = (changes: Partial<Matching>) => update(["", { ...item, ...changes }]);
        const ends = Array.isArray(item.to) ? item.to : [item.to];
        const there = other.filter((column) => isLike(column.type, type));
        const sides = item.is === "between" ? ["From, there", "To, there"] : ["Column there"];
        return (
          <div
            role="group"
            aria-label={`Condition ${index + 1}`}
            className="grid min-w-0 flex-1 gap-2 @lg:grid-cols-[1fr_10rem_1.4fr]"
          >
            <ColumnSelect
              label="Column here"
              placeholder="Column here"
              value={item.column}
              onChange={(column) => put({ column })}
              columns={columns}
              disabled={disabled}
            />
            <Choice
              label="Operator"
              value={item.is}
              options={OPERATORS.map((option) => ({
                ...option,
                label: (isTime(type) && TIMES[option.value]) || option.label,
              }))}
              onChange={(is) => {
                const [first = "", second = ""] = ends;
                const { tolerance = isTime(type) ? "1d" : 1, ...rest } = item;
                update([
                  "",
                  {
                    ...rest,
                    is,
                    to: is === "between" ? [first, second] : first,
                    ...(is === "within" ? { tolerance } : {}),
                  },
                ]);
              }}
              disabled={disabled}
            />
            <div className="flex min-w-0 items-center gap-2">
              {sides.map((label, at) => (
                <div key={label} className="min-w-0 flex-1">
                  <ColumnSelect
                    label={label}
                    placeholder={label}
                    value={ends[at] ?? ""}
                    onChange={(column) =>
                      put({
                        to: sides.length > 1 ? [0, 1].map((end) => (end === at ? column : (ends[end] ?? ""))) : column,
                      })
                    }
                    columns={there.length ? there : other}
                    disabled={disabled}
                  />
                </div>
              ))}
              {item.is === "within" && (
                <div className="flex shrink-0 items-center gap-2 text-sm">
                  within
                  <TextInput
                    className="w-16"
                    value={valueShow(item.tolerance)}
                    onCommit={(next) => put({ tolerance: valueParse(next) })}
                    placeholder={isTime(type) ? "2d" : "10"}
                    aria-label="How far apart"
                    disabled={disabled}
                  />
                </div>
              )}
            </div>
          </div>
        );
      }}
    />
  );
}
