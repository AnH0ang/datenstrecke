import { Trans } from "@lingui/react/macro";

/** Whether a high value of a metric is a good one. */
export const Better = ({ metric, minimize }: { metric: string; minimize: boolean }) =>
  minimize ? (
    <Trans>
      Less <span className="font-mono text-[0.8125rem]">{metric}</span> is better
    </Trans>
  ) : (
    <Trans>
      More <span className="font-mono text-[0.8125rem]">{metric}</span> is better
    </Trans>
  );
