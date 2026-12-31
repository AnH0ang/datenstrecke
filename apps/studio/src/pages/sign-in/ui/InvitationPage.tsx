import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";

import { useSession } from "@/entities/session";
import { guideOffer } from "@/features/guide";
import { errorText, invitationAcceptMutation, invitationGet, type InvitationGetOutput } from "@/shared/api";
import { Loading } from "@/shared/kit";
import { FieldDescription, FieldError, FieldGroup, FieldSeparator } from "@datenstrecke/ui/components/field";

import { AccountForm } from "./AccountForm";
import { Entrance } from "./Entrance";
import { ProviderButtons } from "./ProviderButtons";

/** Where the link of an invitation leads. Its secret is behind the #, which a browser never sends anywhere. */
export function InvitationPage() {
  const secret = useLocation({ select: (location) => location.hash });
  const invitation = useQuery({
    queryKey: ["invitation", secret],
    queryFn: async () => (await invitationGet({ body: { secret }, throwOnError: true })).data,
    enabled: secret !== "",
    retry: false,
  });
  if (invitation.data) return <Acceptance secret={secret} invitation={invitation.data} />;
  return (
    <Entrance title={t`Invitation`}>
      {invitation.isLoading ? (
        <Loading rows={3} />
      ) : (
        <FieldGroup>
          <FieldError>
            {secret ? errorText(invitation.error) : t`This link is not complete. Copy all of it from the message.`}
          </FieldError>
          <FieldDescription className="text-center">
            <Trans>
              Have an account? <Link to="/sign-in">Sign in</Link>
            </Trans>
          </FieldDescription>
        </FieldGroup>
      )}
    </Entrance>
  );
}

function Acceptance({ secret, invitation }: { secret: string; invitation: InvitationGetOutput }) {
  const { data: session } = useSession();
  const { email, project, role, invited_by } = invitation;
  const home = project ? `/projects/${project}/overview` : "/";
  const accept = useMutation({
    ...invitationAcceptMutation(),
    onSuccess: () => {
      // Whoever only joins a project has no demo of their own, so the guide leads through this one.
      if (project) guideOffer(project);
      window.location.assign(home);
    },
  });
  return (
    <Entrance
      title={t`Join ${project || "datenstrecke"}`}
      description={t`${invited_by || t`Somebody`} gave you the role ${role}. Choose a password to make your account.`}
    >
      <FieldGroup>
        {session && session.providers.length > 0 && (
          <>
            <ProviderButtons providers={session.providers} to={home} />
            <FieldSeparator>
              <Trans>or</Trans>
            </FieldSeparator>
          </>
        )}
        <AccountForm
          email={email}
          pending={accept.isPending}
          error={accept.isError ? errorText(accept.error) : undefined}
          onSubmit={(value) => accept.mutate({ body: { ...value, secret } })}
        />
      </FieldGroup>
    </Entrance>
  );
}
