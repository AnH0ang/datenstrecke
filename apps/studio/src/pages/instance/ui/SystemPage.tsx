import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { ExternalLinkIcon, MegaphoneIcon } from "lucide-react";

import { instanceAuditListOptions, systemGetOptions } from "@/shared/api";
import { Facts, Loaded, Page, PageHeader } from "@/shared/kit";
import { bytes, count } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { AuditTable } from "@/widgets/audit-table";

export function SystemPage() {
  const system = useQuery(systemGetOptions());
  const audit = useQuery(instanceAuditListOptions());
  return (
    <Page>
      <PageHeader title={t`System`} description={t`The installation, its store and the embedded services.`} />
      <Loaded query={system} rows={3}>
        {(data) => (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {data.release && (
              <Alert className="md:col-span-2">
                <MegaphoneIcon />
                <AlertTitle>
                  <Trans>Version {data.release.version} is out</Trans>
                </AlertTitle>
                <AlertDescription>
                  <p>
                    <Trans>
                      This installation runs {data.version}. See{" "}
                      <a href={data.release.notes} target="_blank" rel="noreferrer" className="underline">
                        what is new
                      </a>{" "}
                      and{" "}
                      <a href={data.release.guide} target="_blank" rel="noreferrer" className="underline">
                        how to update
                      </a>
                      .
                    </Trans>
                  </p>
                </AlertDescription>
              </Alert>
            )}
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>
                  <Trans>Installation</Trans>
                </CardTitle>
              </CardHeader>
              <CardContent className="px-5">
                <Facts
                  items={{
                    [t`Version`]: <span className="font-mono text-[0.8125rem]">{data.version}</span>,
                    [t`Store`]: (
                      <span className="font-mono text-[0.8125rem]" title={data.store}>
                        {data.store}
                      </span>
                    ),
                    [t`Snapshots`]: count(data.snapshots),
                    [t({ message: "Used", context: "disk space" })]: bytes(data.bytes),
                    [t`Runs`]: count(data.runs),
                  }}
                />
              </CardContent>
            </Card>
            <Card className="gap-4 py-5">
              <CardHeader className="px-5">
                <CardTitle>
                  <Trans>Embedded services</Trans>
                </CardTitle>
                <CardDescription>
                  <Trans>Served through the proxy, which asks for your access before each request.</Trans>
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
                    <Trans>Temporal</Trans> <ExternalLinkIcon />
                  </a>
                </Button>
                <Button variant="outline" asChild>
                  <a href="/admin/" target="_blank" rel="noreferrer">
                    <Trans>Django admin</Trans> <ExternalLinkIcon />
                  </a>
                </Button>
              </CardContent>
            </Card>
          </div>
        )}
      </Loaded>
      <section className="space-y-4">
        <h2 className="text-lg font-extrabold tracking-tight">
          <Trans>Audit log of the instance</Trans>
        </h2>
        <Loaded query={audit}>{({ results }) => <AuditTable entries={results} showProject />}</Loaded>
      </section>
    </Page>
  );
}
