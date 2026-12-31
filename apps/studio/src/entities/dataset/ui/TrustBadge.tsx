import { ArchiveIcon, BadgeCheckIcon } from "lucide-react";

import { Badge } from "@datenstrecke/ui/components/badge";

import { TRUST } from "../model/labels";

/** The label of a dataset. It is quieter than a status, because it says nothing about the last build. */
export function TrustBadge({ trust }: { trust: string }) {
  if (trust !== "certified" && trust !== "deprecated") return null;
  return (
    <Badge variant="outline" className="bg-secondary-background">
      {trust === "certified" ? (
        <BadgeCheckIcon className="text-success-ink" />
      ) : (
        <ArchiveIcon className="text-warning-ink" />
      )}
      {TRUST[trust]}
    </Badge>
  );
}
