import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { accountDeleteMutation, errorText } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Input } from "@datenstrecke/ui/components/input";

/** The end of the own account. The address has to be typed, because nobody can undo it. */
export function DeletionCard({ email }: { email: string }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [typed, setTyped] = useState("");
  const remove = useMutation({
    ...accountDeleteMutation(),
    onSuccess: async () => {
      await navigate({ to: "/sign-in" });
      client.clear();
      toast.success(t`Your account is deleted`);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Delete my account</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            Your name, your address, your roles, tokens and chats are deleted. What you have built stays, and says that
            a deleted account has made it. Commits keep their author. This cannot be undone.
          </Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            remove.mutate({ body: { confirm: typed } });
          }}
        >
          <Input
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            placeholder={t`Type ${email} to confirm`}
            aria-label={t`Type ${email} to confirm`}
            autoComplete="off"
            className="w-80 max-w-full"
          />
          <Button
            type="submit"
            variant="destructive"
            disabled={typed.trim().toLowerCase() !== email.toLowerCase() || remove.isPending}
          >
            <Trans>Delete my account</Trans>
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
