import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { DownloadIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { ActionButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import { Section } from "./Section";

/** The rows of every environment are in it, and the names of everybody. */
const NEEDED = ["project:update", "member:read", "connection:read", "audit:read", "dataset:export"];

export function ExportSection() {
  const { project, allowed } = useEnvironment();
  const blocked = NEEDED.map((scope) => allowed(scope)).find(Boolean);
  const label = (
    <>
      <DownloadIcon /> <Trans>Download</Trans>
    </>
  );
  return (
    <Section
      title={t`Export the project`}
      description={t`One ZIP file with the repository, the uploaded files, what every environment holds now, the models, the runs and the audit log. Secrets are left out.`}
    >
      {blocked ? (
        <ActionButton size="sm" variant="outline" blocked={blocked}>
          {label}
        </ActionButton>
      ) : (
        <Button size="sm" variant="outline" asChild>
          <a href={`/api/v1/projects/${project}/export`} download>
            {label}
          </a>
        </Button>
      )}
    </Section>
  );
}
