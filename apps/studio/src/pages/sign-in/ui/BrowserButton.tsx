import { Trans } from "@lingui/react/macro";
import { ExternalLinkIcon } from "lucide-react";
import { useState } from "react";

import type { SessionGetOutput } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldDescription } from "@datenstrecke/ui/components/field";

type Props = { providers: SessionGetOutput["providers"]; onSignIn: () => void };

/** In the desktop app, one button for all providers. They refuse a window that is not the one of a browser. */
export function BrowserButton({ providers, onSignIn }: Props) {
  const [waiting, setWaiting] = useState(false);
  const company = providers.some(({ id }) => id === "oidc");
  const names = providers.map(({ name }) => name).join(", ");
  return (
    <Field>
      <Button
        type="button"
        variant={company ? "default" : "outline"}
        onClick={() => {
          onSignIn();
          setWaiting(true);
        }}
      >
        <ExternalLinkIcon />
        <Trans>Sign in with your browser</Trans>
      </Button>
      <FieldDescription className="text-center" aria-live="polite">
        {waiting ? <Trans>Go on in your browser. It leads back here.</Trans> : <Trans>For {names}</Trans>}
      </FieldDescription>
    </Field>
  );
}
