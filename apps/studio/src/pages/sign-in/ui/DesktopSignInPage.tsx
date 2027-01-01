import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { useLocation, useSearch } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { errorText, sessionDeleteMutation, sessionHandOverMutation } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldDescription, FieldError, FieldGroup } from "@datenstrecke/ui/components/field";

import { Entrance } from "./Entrance";

/**
 * Where the desktop app sends somebody to sign in. Only a click hands the sign-in over, because any website can open
 * this page.
 */
export function DesktopSignInPage() {
  const { challenge, state } = useSearch({ from: "/desktop-sign-in" });
  const here = useLocation({ select: ({ href }) => href });
  const { data: session } = useSession();
  const handOver = useMutation({
    ...sessionHandOverMutation(),
    onSuccess: ({ code }) =>
      window.location.assign(`datenstrecke://sign-in?${new URLSearchParams({ code, state }).toString()}`),
  });
  const signOut = useMutation({
    ...sessionDeleteMutation(),
    onSuccess: () => window.location.assign(`/sign-in?${new URLSearchParams({ to: here }).toString()}`),
  });
  const account = session?.user?.email ?? "";
  if (!challenge || !state)
    return (
      <Entrance title={t`Sign in to the app`}>
        <FieldError>
          <Trans>This link is not complete. Start again in the app.</Trans>
        </FieldError>
      </Entrance>
    );
  return (
    <Entrance title={t`Sign in to the app`} description={t`The app on this computer gets the account ${account}.`}>
      <FieldGroup>
        <Button onClick={() => handOver.mutate({ body: { challenge } })} disabled={handOver.isPending}>
          <Trans>Open the app</Trans>
        </Button>
        {handOver.isSuccess && (
          <p className="text-center text-sm" role="status">
            <Trans>Go on in the app. You can close this page.</Trans>
          </p>
        )}
        {(handOver.isError || signOut.isError) && <FieldError>{errorText(handOver.error ?? signOut.error)}</FieldError>}
        <FieldDescription className="text-center">
          <Button variant="link" size="sm" onClick={() => signOut.mutate({})} disabled={signOut.isPending}>
            <Trans>Use another account</Trans>
          </Button>
        </FieldDescription>
      </FieldGroup>
    </Entrance>
  );
}
