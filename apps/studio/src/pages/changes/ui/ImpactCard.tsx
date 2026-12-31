import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";
import { ArrowRightIcon, PresentationIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { type Impact, isTraining, type Loss, NodeIcon, type Place, type Reader } from "@/entities/flow";
import type { ContractGetOutput } from "@/shared/api";
import { Hint, Name, StatusBadge, type Tone } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

import { promisedIn } from "../model/contract";
import type { ReportUse } from "../model/reports";

const NOW: Record<Reader["now"], { tone: Tone; text: string; hint: string }> = {
  reads: { tone: "warning", text: t`Still uses it`, hint: t`It names the column on this branch as well` },
  changed: { tone: "success", text: t`Adapted`, hint: t`It no longer uses the column on this branch` },
  gone: { tone: "neutral", text: t`Gone`, hint: t`It is gone itself on this branch` },
  unknown: { tone: "warning", text: t`Look at its code`, hint: t`It runs Python code, which is not followed` },
};

const WITHOUT = {
  tone: "success",
  text: t`Learns without it`,
  hint: t`The next training has one column less`,
} as const;

/** Columns that the branch takes away or gives another type, and who counts on them today. */
export function ImpactCard({
  impact,
  reports,
  contract,
  approved,
}: {
  impact: Impact;
  reports: ReportUse[][];
  /** What the server says about datasets that others count on. */
  contract: ContractGetOutput | undefined;
  approved: boolean;
}) {
  const { losses, unknown } = impact;
  if (!losses.length && !unknown.length) return null;
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          {losses.length ? t`Columns that go away or change their type` : t`Columns that are not known`}
        </CardTitle>
        <CardDescription>
          {losses.length > 0 && (
            <Trans>
              And what uses them in <Name>prod</Name> today.
            </Trans>
          )}{" "}
          {unknown.length > 0 && (
            <>
              {plural(unknown.length, {
                one: "Nothing is known about # dataset until it is built or checked without an error:",
                other: "Nothing is known about # datasets until they are built or checked without an error:",
              })}{" "}
              <Name>{unknown.join(", ")}</Name>.
            </>
          )}
        </CardDescription>
      </CardHeader>
      {losses.length > 0 && (
        <ul className="divide-y border-t">
          {losses.map((loss, index) => (
            <Lost
              key={`${loss.dataset} ${loss.column}`}
              loss={loss}
              reports={reports[index] ?? []}
              promised={promisedIn(loss, contract)}
              approved={approved}
            />
          ))}
        </ul>
      )}
    </Card>
  );
}

function Lost({
  loss,
  reports,
  promised,
  approved,
}: {
  loss: Loss;
  reports: ReportUse[];
  promised: string[];
  approved: boolean;
}) {
  const { dataset, column, whole, before, after, readers, along } = loss;
  const outside = along.filter((spot) => spot.external);
  const inside = along.filter((spot) => !spot.external);
  return (
    <li className="space-y-3 px-5 py-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[0.8125rem]">
          {dataset}
          {!whole && (
            <>
              .<span className="font-bold">{column}</span>
            </>
          )}
        </span>
        {whole ? (
          <StatusBadge tone="destructive">
            <Trans>The dataset is gone</Trans>
          </StatusBadge>
        ) : after ? (
          <span className="flex items-center gap-1.5">
            <Badge variant="outline" className="font-normal">
              {before}
            </Badge>
            <ArrowRightIcon className="size-3" aria-label={t`becomes`} />
            <Badge variant="outline" className="font-normal">
              {after}
            </Badge>
          </span>
        ) : (
          <StatusBadge tone="destructive">
            <Trans>Gone</Trans>
          </StatusBadge>
        )}
        {promised.length > 0 && (
          <StatusBadge tone={approved ? "success" : "warning"}>
            {approved ? t`Approved` : t`Needs an approval`}
          </StatusBadge>
        )}
      </div>
      {promised.length > 0 && (
        <p>
          {whole ? (
            <Trans>
              Certified or shared, so others count on it: <Name>{promised.join(", ")}</Name>.
            </Trans>
          ) : (
            <Trans>
              Certified or shared, so others count on the column: <Name>{promised.join(", ")}</Name>.
            </Trans>
          )}{" "}
          {approved
            ? t`Somebody else has approved that.`
            : t`Somebody without a commit on this branch has to approve that.`}
        </p>
      )}
      {readers.length || reports.length ? (
        <ul className="space-y-2">
          {readers.map((reader) => (
            <ReaderLine key={reader.node} reader={reader} expected={after ? t`the old type` : t`the column`} />
          ))}
          {reports.map((use) => (
            <ReportLine key={use.name} use={use} />
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">
          <Trans>No transform, no check and no report uses it.</Trans>
        </p>
      )}
      {inside.length > 0 && (
        <p className="text-muted-foreground">
          {after ? t`Changes along with it:` : t`Goes away with it:`}{" "}
          <Name>{inside.map((spot) => `${spot.dataset}.${spot.column}`).join(", ")}</Name>
        </p>
      )}
      {outside.map((spot) => (
        <p key={`${spot.dataset} ${spot.column}`} className="text-warning-ink">
          <Trans>
            <Name>{spot.dataset}</Name> is written to a connection. Who reads it there is not known here.
          </Trans>
        </p>
      ))}
    </li>
  );
}

const Places = ({ of }: { of: Place[] }) =>
  of.map((place) => (
    <li key={`${place.label} ${place.text}`} className="truncate" title={place.text}>
      {place.label}: <span className="font-mono">{place.text}</span>
    </li>
  ));

function ReportLine({ use: { name, title, places, now } }: { use: ReportUse }) {
  const { project, env } = useEnvironment();
  const { tone, text, hint } = NOW[now];
  return (
    <li className="flex items-start gap-3">
      <PresentationIcon className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 flex-1">
        <Link
          to="/projects/$project/reports/$report"
          params={{ project, report: name }}
          search={{ env: now === "gone" ? "prod" : env }}
          className="text-info-ink hover:underline"
        >
          {title}
        </Link>
        <ul className="text-xs text-muted-foreground">
          <Places of={places} />
        </ul>
      </div>
      <Hint text={hint}>
        <span tabIndex={0} className="shrink-0">
          <StatusBadge tone={tone}>{text}</StatusBadge>
        </span>
      </Hint>
    </li>
  );
}

function ReaderLine({ reader, expected }: { reader: Reader; expected: string }) {
  const { project, env } = useEnvironment();
  const learns = isTraining(reader.type);
  const { tone, text, hint } = learns && reader.now === "changed" ? WITHOUT : NOW[reader.now];
  return (
    <li className="flex items-start gap-3">
      <NodeIcon type={reader.type} className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 flex-1">
        <Link
          to="/projects/$project"
          params={{ project }}
          search={{ env: reader.now === "gone" ? "prod" : env, node: reader.node }}
          className="font-mono text-[0.8125rem] text-info-ink hover:underline"
        >
          {reader.node}
        </Link>
        <ul className="text-xs text-muted-foreground">
          <Places of={reader.places} />
          {reader.kept && reader.now !== "gone" && (
            <li>
              {learns
                ? t`It only learns again on request. Until then, the model of prod goes on expecting ${expected}.`
                : t`Its model expects ${expected} until it learns again.`}
            </li>
          )}
        </ul>
      </div>
      <Hint text={hint}>
        <span tabIndex={0} className="shrink-0">
          <StatusBadge tone={tone}>{text}</StatusBadge>
        </span>
      </Hint>
    </li>
  );
}
