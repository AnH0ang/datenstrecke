import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { useAllowed, useSession } from "@/entities/session";
import { branchApproveMutation, type ChangeGetOutput, changeGetQueryKey, errorText } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton, Ago, StatusBadge } from "@/shared/kit";
import { shortHash } from "@/shared/lib/format";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";

/** Whether somebody else has approved the branch, and the way to do it. It is there if the project asks for it. */
export function ReviewCard({ change }: { change: ChangeGetOutput }) {
  const { path, project, branch } = useEnvironment();
  const prod = useAllowed(project, "prod");
  const { data: session } = useSession();
  const client = useQueryClient();
  const approve = useMutation({
    ...branchApproveMutation(),
    onSuccess: async () => {
      toast.success(t`${branch} is approved and can be published`);
      await client.invalidateQueries({ queryKey: changeGetQueryKey({ path, query: { branch } }) });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: { comment: "" },
    onSubmit: ({ value }) => approve.mutate({ path, body: { branch, commit: change.head, ...value } }),
  });
  const { required, missing, authors, approvals } = change.review;
  if (!required) return null;
  const own = authors.includes(session?.user?.email.toLowerCase() ?? "");
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Review</Trans>
        </CardTitle>
        <CardDescription>
          {missing ? t`Somebody without a commit on the branch has to approve it` : t`Approved as it is now`}
        </CardDescription>
        <CardAction>
          <StatusBadge tone={missing ? "warning" : "success"}>{missing ? t`Waiting` : t`Approved`}</StatusBadge>
        </CardAction>
      </CardHeader>
      <CardContent className="space-y-4 px-5 text-sm">
        {approvals.length > 0 && (
          <ul className="space-y-3">
            {approvals.map((item) => (
              <li key={`${item.reviewer} ${item.commit}`}>
                <div>
                  <span className="font-bold">{item.reviewer}</span>{" "}
                  <span className="text-muted-foreground">
                    {item.counts ? (
                      <Trans>
                        approved it, <Ago at={item.created_at} />
                      </Trans>
                    ) : (
                      <Trans>
                        approved <span className="font-mono text-xs">{shortHash(item.commit)}</span>,{" "}
                        <Ago at={item.created_at} />
                      </Trans>
                    )}
                  </span>
                </div>
                {item.comment && <p className="wrap-break-word whitespace-pre-wrap">{item.comment}</p>}
                {!item.counts && (
                  <p className="text-warning-ink">
                    <Trans>The branch has changed since, so this does not count any more.</Trans>
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
        {missing &&
          (own ? (
            <p className="text-muted-foreground">
              <Trans>You have a commit on this branch. Send its address to somebody who may publish.</Trans>
            </p>
          ) : (
            <Form form={form} className="space-y-3">
              <form.AppField name="comment">
                {(field) => (
                  <field.TextAreaField
                    id="review-comment"
                    label={t`Comment`}
                    rows={2}
                    maxLength={2000}
                    placeholder={t`What you have looked at (optional)`}
                  />
                )}
              </form.AppField>
              <ActionButton
                type="submit"
                variant="outline"
                className="w-full"
                blocked={prod("flow:publish")}
                disabled={approve.isPending}
              >
                <Trans>Approve</Trans>
              </ActionButton>
            </Form>
          ))}
      </CardContent>
    </Card>
  );
}
