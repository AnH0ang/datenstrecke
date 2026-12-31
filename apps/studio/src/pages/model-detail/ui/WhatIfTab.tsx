import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRightIcon, FlaskConicalIcon, LockIcon, LockOpenIcon, RotateCcwIcon, ShuffleIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  evaluationGetOptions,
  modelCounterfactualListMutation,
  type ModelCounterfactualListOutput,
  modelScoreMutation,
  modelTrainingGetOptions,
  type ModelScoreOutput,
  type Version,
} from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton, Combobox, IconButton, Name } from "@/shared/kit";
import { brief, metric, percent } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Field, FieldDescription, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input as TextBox } from "@datenstrecke/ui/components/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Reasons, reportRead, type RowValues, short } from "@/widgets/evaluation-report";

import {
  type Input,
  isBoolean,
  isDay,
  isMoment,
  isNumeric,
  rowOf,
  rowUsual,
  type Values,
  valuesOf,
} from "../model/values";

type ControlProps = { id: string; input: Input; value: string; onChange: (value: string) => void };

/** The control that fits the column: a number, a date, one of the known texts, or yes and no. */
function Control({ id, input, value, onChange }: ControlProps) {
  if (isBoolean(input)) {
    return (
      <Select value={value || "empty"} onValueChange={(next) => onChange(next === "empty" ? "" : next)}>
        <SelectTrigger id={id} className="w-full font-mono text-[0.8125rem]">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {["true", "false", "empty"].map((item) => (
            <SelectItem key={item} value={item} className="font-mono text-[0.8125rem]">
              {item}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  if (input.choices.length) {
    return (
      <Combobox
        free
        id={id}
        value={value}
        onChange={onChange}
        placeholder={t`empty`}
        options={input.choices.map((item) => ({ value: item }))}
      />
    );
  }
  return (
    <TextBox
      id={id}
      type={isDay(input) ? "date" : isMoment(input) ? "datetime-local" : "text"}
      inputMode={isNumeric(input) ? "decimal" : "text"}
      className="font-mono text-[0.8125rem] md:text-[0.8125rem]"
      placeholder={t`empty`}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

type PredictionProps = {
  answer: ModelScoreOutput;
  task: string;
  /** Of a model that finds anomalies: the score from which on a row is one. */
  limit?: number | undefined;
};

function Prediction({ answer, task, limit }: PredictionProps) {
  const chance = isShare(task);
  const [first] = answer.outputs;
  const said = textOf(answer.prediction);
  // With several classes, the probability of the one that is predicted counts.
  const output = answer.outputs.find((item) => item.outcome === said) ?? first;
  const show = (value: number) => (chance ? percent(value, 1) : short(value));
  // An algorithm that only names a cluster is never more or less sure of it.
  const graded =
    chance && !(task === "clustering" && answer.outputs.every((item) => item.value === 0 || item.value === 1));
  return (
    <div className="space-y-5">
      <div className="on-bright rounded-lg border bg-main p-4">
        <div className="text-sm">
          <Trans>The model says</Trans>
        </div>
        <div className="truncate font-mono text-3xl font-extrabold tracking-tight">
          {task === "anomalies"
            ? answer.prediction === true
              ? t`An anomaly`
              : t`Nothing odd`
            : typeof answer.prediction === "number" && !chance
              ? metric(answer.prediction)
              : said}
        </div>
        {task === "anomalies" && output && (
          <div className="mt-1 text-xs">
            {limit === undefined
              ? t`Its score is ${show(output.value)}`
              : t`Its score is ${show(output.value)}. Above ${show(limit)}, a row is an anomaly`}
          </div>
        )}
        {graded && (
          <div className="mt-2 space-y-1">
            {answer.outputs.map((item) => (
              <div
                key={item.outcome}
                className="grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)_3.5rem] items-center gap-2 text-xs"
              >
                <span className="truncate font-mono">{item.outcome}</span>
                <span className="h-3 overflow-hidden rounded-full border bg-white">
                  <span className="block h-full border-r bg-pop-indigo" style={{ width: `${item.value * 100}%` }} />
                </span>
                <span className="text-right font-bold tabular-nums">{show(item.value)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
      {answer.reasons.length > 0 && output?.usual !== null && output?.usual !== undefined ? (
        <div className="space-y-2">
          <h4 className="text-sm font-bold">
            <Trans>Why</Trans>
          </h4>
          <p className="text-xs text-muted-foreground">
            {task === "clustering" ? (
              <Trans>
                <Name>{output.outcome}</Name> gets {show(output.usual)} of the usual rows. These values move that to{" "}
                {show(output.value)}, in percentage points.
              </Trans>
            ) : chance ? (
              <Trans>
                <Name>{output.outcome}</Name> has a probability of {show(output.usual)} on average. These values move it
                to {show(output.value)}, in percentage points.
              </Trans>
            ) : task === "anomalies" ? (
              t`The average score is ${show(output.usual)}. These values move it to ${show(output.value)}.`
            ) : (
              t`The average prediction is ${show(output.usual)}. These values move it to ${show(output.value)}.`
            )}
          </p>
          <Reasons reasons={answer.reasons} chance={chance} />
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">
          <Trans>This version was trained before reasons could be given. Train the model again to see them.</Trans>
        </p>
      )}
    </div>
  );
}

/** Whether the outputs are shares of a whole: the probabilities of classes, or how sure a row is of each cluster. */
const isShare = (task: string) => task === "classification" || task === "clustering";

type Found = ModelCounterfactualListOutput["found"][number];

/** One way to another result: what would have to be different. */
const Way = ({ found, chance, noun, onTry }: { found: Found; chance: boolean; noun: string; onTry: () => void }) => (
  <li className="flex items-center gap-3 rounded-md border bg-secondary-background p-3">
    <ul className="min-w-0 flex-1 space-y-1">
      {found.changes.map((change) => (
        <li key={change.feature} className="flex flex-wrap items-center gap-1.5 font-mono text-xs">
          <span className="font-bold">{change.feature}</span>
          <span className="text-muted-foreground line-through">{brief(textOf(change.before, t`empty`))}</span>
          <ArrowRightIcon className="size-3" aria-label={t`to`} />
          <span>{brief(textOf(change.after, t`empty`))}</span>
        </li>
      ))}
    </ul>
    <span className="shrink-0 text-right text-xs">
      <span className="block font-mono text-muted-foreground">{found.outcome || noun}</span>
      <span className="font-bold tabular-nums">{chance ? percent(found.value, 1) : short(found.value)}</span>
    </span>
    <Button type="button" size="xs" variant="outline" onClick={onTry}>
      <Trans>Try it</Trans>
    </Button>
  </li>
);

type Props = { node: string; version: Version; start: RowValues | null };

/** Type a row, see what the model says and why, and what would change its mind. */
export function WhatIfTab({ node, version, start }: Props) {
  const { project, query, allowed } = useEnvironment();
  const { inputs } = version;
  const { task } = version;
  const chance = isShare(task);
  const [fixed, setFixed] = useState<string[]>([]);
  const [wish, setWish] = useState<string | null>(null);
  // Of an odd row somebody asks what would make it a usual one.
  const [bound, setBound] = useState<"min" | "max">(task === "anomalies" ? "max" : "min");
  const path = { project, node, fingerprint: version.snapshot.fingerprint };
  const training = useQuery({
    ...modelTrainingGetOptions({
      path: { project, node },
      query: { ...query, fingerprint: version.snapshot.fingerprint },
    }),
    enabled: task === "anomalies",
  });
  const limit = training.data?.anomalies?.limit;
  const evaluation = version.evaluations[0];
  const measured = useQuery({
    ...evaluationGetOptions({
      path: { project, node: evaluation?.node ?? "", fingerprint: evaluation?.fingerprint ?? "" },
      query,
    }),
    enabled: evaluation !== undefined,
    staleTime: Number.POSITIVE_INFINITY,
  });
  // The line that the flow draws, so that the answer is the one that a scored row would get.
  const threshold = reportRead(measured.data?.report).threshold;
  const score = useMutation(modelScoreMutation());
  const ways = useMutation(modelCounterfactualListMutation());
  // The form shows fewer digits than its values have.
  const [exact, setExact] = useState(() => start ?? rowUsual(inputs));
  const ask = (values: Values, row = exact) => {
    ways.reset();
    score.mutate({ path, query, body: { row: rowOf(inputs, values, row), threshold } });
  };
  const form = useAppForm({
    defaultValues: valuesOf(inputs, start ?? rowUsual(inputs)),
    onSubmit: ({ value }) => ask(value),
  });
  const said = textOf(score.data?.prediction);
  // The other class of two is what somebody asks for, so it is offered first.
  const others = version.classes.filter((name) => name.toLowerCase() !== said.toLowerCase());
  const wanted = chance ? (others.find((name) => name === wish) ?? others[0] ?? "") : (wish ?? textOf(limit));
  const search = () =>
    ways.mutate({
      path,
      query,
      body: {
        row: rowOf(inputs, form.state.values, exact),
        threshold,
        fixed,
        ...(chance ? { outcome: wanted } : { [bound]: Number(wanted) }),
      },
    });
  const fill = (changes: Found["changes"]) => {
    const row = { ...exact, ...Object.fromEntries(changes.map((item) => [item.feature, item.after])) };
    const shown = valuesOf(inputs, row);
    const next = {
      ...form.state.values,
      ...Object.fromEntries(changes.map(({ feature }) => [feature, shown[feature] ?? ""])),
    };
    setExact(row);
    form.reset(next, { keepDefaultValues: true });
    ask(next, row);
  };
  return (
    <Form form={form} className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
      <Card className="gap-5 py-5">
        <CardHeader className="px-5">
          <CardTitle>
            <Trans>What if…</Trans>
          </CardTitle>
          <CardDescription>
            {start ? t`The row that you picked.` : t`The usual value of each feature.`}{" "}
            <Trans>
              Change the values and ask version {version.version} what it says. A lock keeps a value while changes are
              searched.
            </Trans>{" "}
            {threshold !== null &&
              threshold !== 0.5 &&
              t`The threshold is ${short(threshold)}, as in ${evaluation?.node ?? ""}.`}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 px-5 sm:grid-cols-2">
          {inputs.map((input) => {
            const id = `what-if-${input.name}`;
            const held = fixed.includes(input.name);
            return (
              <form.Field key={input.name} name={input.name}>
                {(field) => (
                  <Field>
                    <FieldLabel htmlFor={id} className="font-mono text-[0.8125rem]">
                      {input.name}
                    </FieldLabel>
                    <div className="flex items-center gap-1">
                      <Control id={id} input={input} value={field.state.value ?? ""} onChange={field.handleChange} />
                      <IconButton
                        type="button"
                        label={held ? t`Let ${input.name} change` : t`Keep ${input.name} as it is`}
                        aria-pressed={held}
                        onClick={() =>
                          setFixed(held ? fixed.filter((name) => name !== input.name) : [...fixed, input.name])
                        }
                      >
                        {held ? <LockIcon /> : <LockOpenIcon className="opacity-40" />}
                      </IconButton>
                    </div>
                    {input.min !== null && input.max !== null && (
                      <FieldDescription className="text-xs">
                        <Trans>
                          {short(input.min)} to {short(input.max)} in the training data
                        </Trans>
                      </FieldDescription>
                    )}
                  </Field>
                )}
              </form.Field>
            );
          })}
        </CardContent>
        <CardFooter className="gap-2 px-5">
          <Button type="submit" disabled={score.isPending}>
            {score.isPending ? <Spinner /> : <FlaskConicalIcon />} <Trans>Predict</Trans>
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setExact(start ?? rowUsual(inputs));
              form.reset();
            }}
          >
            <RotateCcwIcon /> <Trans>Start over</Trans>
          </Button>
        </CardFooter>
      </Card>
      <div className="space-y-6 lg:sticky lg:top-6">
        <Card className="gap-4 py-5">
          <CardHeader className="px-5">
            <CardTitle>
              <Trans>Prediction</Trans>
            </CardTitle>
          </CardHeader>
          <CardContent className="px-5" aria-live="polite">
            {score.error ? (
              <p className="text-sm text-destructive-ink" role="alert">
                {errorText(score.error)}
              </p>
            ) : score.data ? (
              <Prediction answer={score.data} task={task} limit={limit} />
            ) : (
              <p className="text-sm text-muted-foreground">
                {score.isPending
                  ? t`The model is being loaded, which takes a few seconds.`
                  : t`Click Predict to see what the model says about this row.`}
              </p>
            )}
          </CardContent>
        </Card>
        {score.data && (
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                <Trans>What would change it?</Trans>
              </CardTitle>
              <CardDescription>
                <Trans>The smallest changes that lead to another result</Trans>
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 px-5">
              <div className="flex items-center gap-2">
                {chance ? (
                  <Select value={wanted} onValueChange={setWish}>
                    <SelectTrigger
                      aria-label={task === "clustering" ? t`Wanted cluster` : t`Wanted class`}
                      className="w-full font-mono text-[0.8125rem]"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {others.map((name) => (
                        <SelectItem key={name} value={name} className="font-mono text-[0.8125rem]">
                          {name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                ) : (
                  <>
                    <Select value={bound} onValueChange={(next) => setBound(next as "min" | "max")}>
                      <SelectTrigger aria-label={t`Direction`} className="w-32 shrink-0">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="min">
                          <Trans>at least</Trans>
                        </SelectItem>
                        <SelectItem value="max">
                          <Trans>at most</Trans>
                        </SelectItem>
                      </SelectContent>
                    </Select>
                    <TextBox
                      inputMode="decimal"
                      aria-label={t`Wanted value`}
                      value={wanted}
                      onChange={(event) => setWish(event.target.value)}
                    />
                  </>
                )}
                <ActionButton
                  type="button"
                  variant="outline"
                  blocked={allowed("dataset:preview")}
                  disabled={ways.isPending || wanted.trim() === "" || (!chance && !Number.isFinite(Number(wanted)))}
                  onClick={search}
                >
                  {ways.isPending ? <Spinner /> : <ShuffleIcon />} <Trans context="verb">Search</Trans>
                </ActionButton>
              </div>
              {ways.error && (
                <p className="text-sm text-destructive-ink" role="alert">
                  {errorText(ways.error)}
                </p>
              )}
              {ways.data &&
                (ways.data.found.length ? (
                  <ul className="space-y-2">
                    {ways.data.found.map((found, index) => (
                      <Way
                        key={index}
                        found={found}
                        chance={chance}
                        noun={task === "anomalies" ? t`score` : t`prediction`}
                        onTry={() => fill(found.changes)}
                      />
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    {ways.data.already
                      ? t`The model says so already.`
                      : fixed.length
                        ? t`No row like those of the training data gets there while these values are locked.`
                        : t`No row like those of the training data gets there.`}
                  </p>
                ))}
            </CardContent>
          </Card>
        )}
      </div>
    </Form>
  );
}
