import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";

import { accountCreateMutation, errorText, signUpGet } from "@/shared/api";
import { Loading } from "@/shared/kit";
import { FieldDescription, FieldError, FieldGroup } from "@datenstrecke/ui/components/field";

import { AccountForm } from "./AccountForm";
import { Entrance } from "./Entrance";

/** Where the link of a sign-up leads. Its secret is behind the #, which a browser never sends anywhere. */
export function SignUpConfirmPage() {
  const secret = useLocation({ select: (location) => location.hash });
  const address = useQuery({
    queryKey: ["sign-up", secret],
    queryFn: async () => (await signUpGet({ body: { secret }, throwOnError: true })).data,
    enabled: secret !== "",
    retry: false,
  });
  const create = useMutation({ ...accountCreateMutation(), onSuccess: () => window.location.assign("/") });
  if (address.data)
    return (
      <Entrance
        title={t`Almost there`}
        description={t`Your address is confirmed. Choose a password to make your account.`}
      >
        <AccountForm
          email={address.data.email}
          pending={create.isPending}
          error={create.isError ? errorText(create.error) : undefined}
          onSubmit={(value) => create.mutate({ body: { ...value, secret } })}
        />
      </Entrance>
    );
  return (
    <Entrance title={t`Sign up`}>
      {address.isLoading ? (
        <Loading rows={3} />
      ) : (
        <FieldGroup>
          <FieldError>
            {secret ? errorText(address.error) : t`This link is not complete. Copy all of it from the message.`}
          </FieldError>
          <FieldDescription className="text-center">
            <Trans>
              <Link to="/sign-up">Ask for a new link</Link> or <Link to="/sign-in">sign in</Link>
            </Trans>
          </FieldDescription>
        </FieldGroup>
      )}
    </Entrance>
  );
}
