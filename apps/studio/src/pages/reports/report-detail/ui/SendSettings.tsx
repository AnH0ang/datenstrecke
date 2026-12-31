import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";
import { channelListOptions } from "@/shared/api";
import { StatusBadge } from "@/shared/kit";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { FieldLegend, FieldSet } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";

type Props = { to: string[]; onChange: (to: string[]) => void };

/** Who gets the report by e-mail. The channels stand on the server, and the report only names them. */
export function SendSettings({ to, onChange }: Props) {
  const { project, env, path, allowed } = useEnvironment();
  const { data } = useQuery({ ...channelListOptions({ path }), enabled: !allowed("connection:read") });
  const channels = data?.channels.filter((channel) => channel.kind === "email");
  const names = [...new Set([...(channels ?? []).map((channel) => channel.name), ...to])];
  return (
    <FieldSet className="gap-2">
      <FieldLegend variant="label" className="mb-0 font-bold">
        <Trans>Send by e-mail</Trans>
      </FieldLegend>
      <p className="text-xs text-muted-foreground">
        <Trans>
          Once it is published, after each build that renews its data in prod. Whoever gets the e-mail sees these
          numbers, also without an account.
        </Trans>
      </p>
      {names.map((name) => {
        const channel = channels?.find((item) => item.name === name);
        return (
          <Label key={name} className="flex-wrap font-normal">
            <Checkbox
              checked={to.includes(name)}
              onCheckedChange={(on) => onChange(on === true ? [...to, name] : to.filter((other) => other !== name))}
            />
            <span className="font-mono text-[0.8125rem]">{name}</span>
            {channel && <span className="min-w-0 truncate text-xs text-muted-foreground">{channel.target}</span>}
            {channels && !channel && (
              <StatusBadge tone="warning">
                <Trans>No such e-mail channel</Trans>
              </StatusBadge>
            )}
          </Label>
        );
      })}
      {channels?.length === 0 && (
        <p className="text-xs">
          <Trans>
            Add a channel for an e-mail address in the{" "}
            <Link
              to="/projects/$project/settings/notifications"
              params={{ project }}
              search={{ env }}
              className="font-bold underline"
            >
              settings
            </Link>{" "}
            first.
          </Trans>
        </p>
      )}
    </FieldSet>
  );
}
