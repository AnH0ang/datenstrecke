import { Link } from "@tanstack/react-router";
import { ArrowRightIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { type Impact, isTraining, type Loss, NodeIcon, type Reader } from "@/entities/flow";
import { Hint, Name, StatusBadge, type Tone } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";

const NOW: Record<Reader["now"], { tone: Tone; text: string; hint: string }> = {
  reads: { tone: "warning", text: "Still uses it", hint: "It names the column on this branch as well" },
  changed: { tone: "success", text: "Adapted", hint: "It no longer uses the column on this branch" },
  gone: { tone: "neutral", text: "Gone", hint: "The transform itself is gone on this branch" },
  unknown: { tone: "warning", text: "Look at its code", hint: "It runs Python code, which is not followed" },
};

const WITHOUT = { tone: "success", text: "Learns without it", hint: "The next training has one column less" } as const;

/** Columns that the branch takes away or gives another type, and who counts on them today. */
export function ImpactCard({ impact }: { impact: Impact }) {
  const { losses, unknown } = impact;
  if (!losses.length && !unknown.length) return null;
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          {losses.length ? "Columns that go away or change their type" : "Columns that are not known"}
        </CardTitle>
        <CardDescription>
          {losses.length > 0 && (
            <>
              And what uses them in <Name>prod</Name> today.{" "}
            </>
          )}
          {unknown.length > 0 && (
            <>
              Nothing is known about {plural(unknown.length, "dataset")} until{" "}
              {unknown.length === 1 ? "it is" : "they are"} built or checked without an error:{" "}
              <Name>{unknown.join(", ")}</Name>.
            </>
          )}
        </CardDescription>
      </CardHeader>
      {losses.length > 0 && (
        <ul className="divide-y border-t">
          {losses.map((loss) => (
            <Lost key={`${loss.dataset} ${loss.column}`} loss={loss} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function Lost({ loss }: { loss: Loss }) {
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
          <StatusBadge tone="destructive">The dataset is gone</StatusBadge>
        ) : after ? (
          <span className="flex items-center gap-1.5">
            <Badge variant="outline" className="font-normal">
              {before}
            </Badge>
            <ArrowRightIcon className="size-3" aria-label="becomes" />
            <Badge variant="outline" className="font-normal">
              {after}
            </Badge>
          </span>
        ) : (
          <StatusBadge tone="destructive">Gone</StatusBadge>
        )}
      </div>
      {readers.length ? (
        <ul className="space-y-2">
          {readers.map((reader) => (
            <ReaderLine key={reader.node} reader={reader} expected={after ? "the old type" : "the column"} />
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">No transform and no check uses it.</p>
      )}
      {inside.length > 0 && (
        <p className="text-muted-foreground">
          {after ? "Changes along with it" : "Goes away with it"}:{" "}
          <Name>{inside.map((spot) => `${spot.dataset}.${spot.column}`).join(", ")}</Name>
        </p>
      )}
      {outside.map((spot) => (
        <p key={`${spot.dataset} ${spot.column}`} className="text-warning-ink">
          <Name>{spot.dataset}</Name> is written to a connection. Who reads it there is not known here.
        </p>
      ))}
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
          {reader.places.map((place) => (
            <li key={`${place.label} ${place.text}`} className="truncate" title={place.text}>
              {place.label}: <span className="font-mono">{place.text}</span>
            </li>
          ))}
          {reader.kept && reader.now !== "gone" && (
            <li>
              {learns
                ? `It only learns again on request. Until then, the model of prod goes on expecting ${expected}.`
                : `Its model expects ${expected} until it learns again.`}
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
