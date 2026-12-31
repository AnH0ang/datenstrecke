import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { UserPlusIcon, XIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { usePeople } from "@/entities/person";
import { useAllowed, useSession } from "@/entities/session";
import {
  branchApproveMutation,
  type ChangeGetOutput,
  changeGetQueryKey,
  errorText,
  inboxListQueryKey,
  reviewAskMutation,
  reviewRefuseMutation,
  reviewWithdrawMutation,
} from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton, Ago, Combobox, StatusBadge } from "@/shared/kit";
import { shortHash } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Button } from "@datenstrecke/ui/components/button";

import type { Asked } from "../model/contract";

type Request = ChangeGetOutput["review"]["requests"][number];

/** Who has looked at the branch and who was asked to, with the way to answer. */
export function ReviewCard({ change, asked }: { change: ChangeGetOutput; asked: Asked }) {
  const { path, project, branch, allowed } = useEnvironment();
  const prod = useAllowed(project, "prod");
  const { data: session } = useSession();
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: changeGetQueryKey({ path, query: { branch } }) }),
      client.invalidateQueries({ queryKey: inboxListQueryKey() }),
    ]);
  const onError = (error: unknown) => toast.error(errorText(error));
  const approve = useMutation({
    ...branchApproveMutation(),
    onSuccess: async () => {
      toast.success(t`${branch} is approved and can be published`);
      await refresh();
    },
    onError,
  });
  const refuse = useMutation({
    ...reviewRefuseMutation(),
    onSuccess: async () => {
      toast.success(t`They hear what you want changed`);
      form.reset();
      await refresh();
    },
    onError,
  });
  const withdraw = useMutation({ ...reviewWithdrawMutation(), onSuccess: refresh, onError });
  const form = useAppForm({
    defaultValues: { comment: "" },
    onSubmit: ({ value }) => approve.mutate({ path, body: { branch, commit: change.head, ...value } }),
  });
  const { authors, nameless, approvals, requests } = change.review;
  const { required, missing, because } = asked;
  const own = authors.includes(session?.user?.email.toLowerCase() ?? "");
  const mine = requests.find((item) => item.reviewer_id === session?.user?.id);
  const wanted = requests.some((item) => item.answer === "changes" && item.current);
  const waiting = missing || requests.some((item) => !item.answer);
  const approved = approvals.some((item) => item.counts);
  // Whoever was asked and has not answered about the newest commit, and whoever can give the approval that is missing.
  const answers = !nameless && !own && ((mine && !(mine.answer && mine.current)) || missing);
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Review</Trans>
        </CardTitle>
        <CardDescription>
          {nameless && required
            ? t`Nobody can approve the branch`
            : missing
              ? t`Somebody without a commit on the branch has to approve it`
              : approved
                ? t`Approved as it is now`
                : t`Somebody else can look at the branch before you publish it`}
        </CardDescription>
        <CardAction>
          {wanted ? (
            <StatusBadge tone="destructive">{t`Changes wanted`}</StatusBadge>
          ) : approved ? (
            <StatusBadge tone="success">{t`Approved`}</StatusBadge>
          ) : (
            waiting && <StatusBadge tone="warning">{t`Waiting`}</StatusBadge>
          )}
        </CardAction>
      </CardHeader>
      <CardContent className="space-y-4 px-5 text-sm">
        {because.length > 0 && (
          <div>
            <p>
              <Trans>Others count on these datasets, and this branch takes something away from them:</Trans>
            </p>
            <ul className="mt-1 list-disc pl-4 wrap-break-word text-muted-foreground">
              {because.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          </div>
        )}
        {(approvals.length > 0 || requests.length > 0) && (
          <ul className="space-y-3">
            {requests
              .filter((item) => item.answer !== "approved")
              .map((item) => (
                <Asked
                  key={item.reviewer_id}
                  request={item}
                  blocked={allowed("flow:write")}
                  onWithdraw={() => withdraw.mutate({ path, body: { branch, reviewer: item.reviewer_id } })}
                />
              ))}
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
                {item.commit !== change.head && (
                  <p className="text-warning-ink">
                    <Trans>The branch has changed since, so this does not count any more.</Trans>
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
        {missing && nameless && (
          <p className="text-muted-foreground">
            <Trans>
              A commit on this branch does not say which person stands behind it, such as one that came with an old
              service token. Make a new token, and bring the changes onto a new branch.
            </Trans>
          </p>
        )}
        {answers && (
          <Form form={form} className="space-y-3">
            {mine?.message && (
              <blockquote className="border-l-2 pl-3 wrap-break-word whitespace-pre-wrap text-muted-foreground">
                {mine.message}
              </blockquote>
            )}
            <form.AppField name="comment">
              {(field) => (
                <field.TextAreaField
                  id="review-comment"
                  label={t`Comment`}
                  rows={2}
                  maxLength={2000}
                  placeholder={
                    mine ? t`What you have looked at, or what has to change` : t`What you have looked at (optional)`
                  }
                />
              )}
            </form.AppField>
            <div className="flex flex-wrap gap-2">
              <ActionButton
                type="submit"
                variant="outline"
                className="flex-1"
                blocked={prod("flow:publish")}
                disabled={approve.isPending || refuse.isPending}
              >
                <Trans>Approve</Trans>
              </ActionButton>
              {mine && (
                <form.Subscribe selector={({ values }) => values.comment.trim()}>
                  {(comment) => (
                    <ActionButton
                      type="button"
                      variant="outline"
                      className="flex-1"
                      blocked={prod("flow:publish") ?? (comment ? undefined : t`Say in the comment what has to change`)}
                      disabled={approve.isPending || refuse.isPending}
                      onClick={() => refuse.mutate({ path, body: { branch, commit: change.head, comment } })}
                    >
                      <Trans>Ask for changes</Trans>
                    </ActionButton>
                  )}
                </form.Subscribe>
              )}
            </div>
          </Form>
        )}
        {!nameless &&
          change.ahead > 0 &&
          (asking ? (
            <AskForm change={change} onDone={() => setAsking(false)} onAsked={refresh} />
          ) : (
            <ActionButton
              size="sm"
              variant="outline"
              className="w-full"
              blocked={allowed("flow:write")}
              onClick={() => setAsking(true)}
            >
              <UserPlusIcon /> <Trans>Ask for a review</Trans>
            </ActionButton>
          ))}
      </CardContent>
    </Card>
  );
}

/** Somebody who was asked, until they approve. */
function Asked({
  request,
  blocked,
  onWithdraw,
}: {
  request: Request;
  blocked: string | undefined;
  onWithdraw: () => void;
}) {
  const { reviewer, answer, comment, current, asked_by } = request;
  return (
    <li>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <span className="font-bold">{reviewer}</span>{" "}
          <span className="text-muted-foreground">
            {answer ? (
              <Trans>
                wants changes, <Ago at={request.answered_at ?? request.asked_at} />
              </Trans>
            ) : (
              <Trans>
                was asked by {asked_by}, <Ago at={request.asked_at} />
              </Trans>
            )}
          </span>
        </div>
        <ActionButton
          size="icon-xs"
          variant="ghost"
          aria-label={t`Take back the request to ${reviewer}`}
          blocked={blocked}
          onClick={onWithdraw}
        >
          <XIcon />
        </ActionButton>
      </div>
      {comment && <p className="wrap-break-word whitespace-pre-wrap">{comment}</p>}
      {answer && !current && (
        <p className="text-muted-foreground">
          <Trans>The branch has changed since. Ask them once more when it is ready.</Trans>
        </p>
      )}
    </li>
  );
}

function AskForm({
  change,
  onDone,
  onAsked,
}: {
  change: ChangeGetOutput;
  onDone: () => void;
  onAsked: () => Promise<unknown>;
}) {
  const { path, project, branch } = useEnvironment();
  const { authors } = change.review;
  const people = usePeople(project, (person) => person.can_publish && !authors.includes(person.email.toLowerCase()));
  const ask = useMutation({
    ...reviewAskMutation(),
    onSuccess: async () => {
      toast.success(t`They find it in their inbox`);
      await onAsked();
      onDone();
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: { reviewer: "", message: "" },
    onSubmit: ({ value }) =>
      ask.mutate({ path, body: { branch, reviewers: [value.reviewer], message: value.message } }),
  });
  return (
    <Form form={form} className="space-y-3">
      <form.Field name="reviewer">
        {(field) => (
          <Combobox
            mono={false}
            label={t`Who should look at it`}
            value={field.state.value}
            options={people}
            onChange={field.handleChange}
            placeholder={people.length ? t`Choose a person…` : t`Nobody else may publish this project`}
            disabled={!people.length}
          />
        )}
      </form.Field>
      <form.AppField name="message">
        {(field) => (
          <field.TextAreaField
            id="review-message"
            label={t`Message`}
            rows={2}
            maxLength={2000}
            placeholder={t`What to look at (optional)`}
          />
        )}
      </form.AppField>
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={({ values }) => values.reviewer}>
          {(reviewer) => (
            <Button type="submit" size="sm" disabled={!reviewer || ask.isPending}>
              <Trans>Ask</Trans>
            </Button>
          )}
        </form.Subscribe>
      </div>
    </Form>
  );
}
