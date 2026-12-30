import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";
import { AGENTS } from "@/entities/flow";
import { agentsFileGetOptions } from "@/shared/api";
import { count } from "@/shared/lib/format";

/** Whether the project has rules for the assistant, as they stand on the branch that is open. */
export function Rules({ start }: { /** Nothing was said yet, so there is room to offer them. */ start: boolean }) {
  const { path, branch, env, isMain, allowed } = useEnvironment();
  const { data } = useQuery({
    ...agentsFileGetOptions({ path, query: { ref: branch } }),
    enabled: !allowed("flow:read"),
  });
  const link = (text: string) => (
    <Link
      to="/projects/$project/files"
      params={path}
      search={{ env, path: AGENTS }}
      className="text-info-ink hover:underline"
    >
      {text}
    </Link>
  );
  if (!data) return null;
  if (!data.text)
    return (
      start &&
      !isMain &&
      !allowed("code:write") && (
        <p className="px-1 pb-2 text-xs text-muted-foreground">
          <Trans>Are there names or habits that it should keep to?</Trans> {link(t`Write rules for this project`)}
        </p>
      )
    );
  return (
    <p className="px-1 pb-2 text-xs text-muted-foreground">
      <Trans>Follows the rules in {link(AGENTS)}</Trans>
      {data.cut && t`, up to the first ${count(data.text.length)} of ${count(data.size)} characters`}
    </p>
  );
}
