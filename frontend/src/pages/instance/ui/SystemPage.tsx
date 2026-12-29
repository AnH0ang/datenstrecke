import { useQuery } from "@tanstack/react-query";
import { ExternalLinkIcon, MegaphoneIcon } from "lucide-react";

import { instanceAuditListOptions, systemGetOptions } from "@/shared/api";
import { Facts, Loaded, Page, PageHeader } from "@/shared/kit";
import { bytes, count } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { AuditTable } from "@/widgets/audit-table";

export function SystemPage() {
  const system = useQuery(systemGetOptions());
  const audit = useQuery(instanceAuditListOptions());
  return (
    <Page>
      <PageHeader title="System" description="The installation, its store and the embedded services." />
      <Loaded query={system} rows={3}>
        {(data) => (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {data.release && (
              <Alert className="md:col-span-2">
                <MegaphoneIcon />
                <AlertTitle>Version {data.release.version} is out</AlertTitle>
                <AlertDescription>
                  <p>
                    This installation runs {data.version}. See{" "}
                    <a href={data.release.notes} target="_blank" rel="noreferrer" className="underline">
                      what is new
                    </a>{" "}
                    and{" "}
                    <a href={data.release.guide} target="_blank" rel="noreferrer" className="underline">
                      how to update
                    </a>
                    .
                  </p>
                </AlertDescription>
              </Alert>
            )}
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>Installation</CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                <Facts
                  items={{
                    Version: <span className="font-mono text-[0.8125rem]">{data.version}</span>,
                    Store: (
                      <span className="font-mono text-[0.8125rem]" title={data.store}>
                        {data.store}
                      </span>
                    ),
                    Snapshots: count(data.snapshots),
                    Used: bytes(data.bytes),
                    Runs: count(data.runs),
                  }}
                />
              </CardContent>
            </Card>
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>Embedded services</CardTitle>
                <CardDescription>
                  Served through the proxy, which asks for your access before each request.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2 px-5">
                <Button variant="outline" asChild>
                  <a href="/mlflow/" target="_blank" rel="noreferrer">
                    MLflow <ExternalLinkIcon />
                  </a>
                </Button>
                <Button variant="outline" asChild>
                  <a href="/temporal/" target="_blank" rel="noreferrer">
                    Temporal <ExternalLinkIcon />
                  </a>
                </Button>
                <Button variant="outline" asChild>
                  <a href="/admin/" target="_blank" rel="noreferrer">
                    Django admin <ExternalLinkIcon />
                  </a>
                </Button>
              </CardContent>
            </Card>
          </div>
        )}
      </Loaded>
      <section className="space-y-4">
        <h2 className="text-lg font-extrabold tracking-tight">Audit log of the instance</h2>
        <Loaded query={audit}>{({ results }) => <AuditTable entries={results} showProject />}</Loaded>
      </section>
    </Page>
  );
}
