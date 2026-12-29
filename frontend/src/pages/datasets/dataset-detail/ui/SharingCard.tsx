import type { NodeGetOutput } from "@/shared/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";

type Props = Pick<NodeGetOutput, "readers"> & { state: Pick<NodeGetOutput["state"], "shared_with"> };

/** Which other projects may read a dataset, and which ones do. */
export function SharingCard({ state: { shared_with: shared }, readers }: Props) {
  if (!shared.length) return null;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>Shared</CardTitle>
        <CardDescription>
          {shared.includes("*") ? "Every project on this server" : shared.join(", ")} may read what prod holds.
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5 text-sm">
        {readers.length ? (
          <>
            <p>These datasets read it. A column that goes away needs the approval of a second person.</p>
            <ul className="mt-2 divide-y divide-border/20">
              {readers.map(({ project, name }) => (
                <li key={`${project}/${name}`} className="truncate py-1.5 font-mono text-[0.8125rem]">
                  {project}/{name}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-muted-foreground">No project reads it yet.</p>
        )}
      </CardContent>
    </Card>
  );
}
