import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import type { ReactNode } from "react";

import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldError, FieldGroup } from "@datenstrecke/ui/components/field";

import { Entrance } from "./Entrance";

type Props = {
  children: ReactNode;
  pending: boolean;
  /** Why the last try to send it again came to nothing. */
  error: string | undefined;
  /** What the next try needs, such as a captcha. */
  extra?: ReactNode;
  onAgain: () => void;
  onRestart: () => void;
};

/** What to do after asking for a link by e-mail. The text says whether it went out only as far as anybody may know. */
export const LinkSent = ({ children, pending, error, extra, onAgain, onRestart }: Props) => (
  <Entrance title={t`Check your inbox`}>
    <FieldGroup>
      <p role="status" className="text-sm">
        {children}
      </p>
      <FieldDescription>
        <Trans>Nothing there? Look in your spam folder too, or send it again.</Trans>
      </FieldDescription>
      {error && <FieldError>{error}</FieldError>}
      {extra}
      <div className="flex flex-col gap-3">
        <Button variant="outline" disabled={pending} onClick={onAgain}>
          <Trans>Send it again</Trans>
        </Button>
        <Button variant="ghost" onClick={onRestart}>
          <Trans>Use another address</Trans>
        </Button>
      </div>
    </FieldGroup>
  </Entrance>
);
