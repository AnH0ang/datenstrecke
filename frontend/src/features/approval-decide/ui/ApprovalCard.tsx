import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { toast } from "sonner";

import { approvalDecideMutation, errorText, inboxListQueryKey, runGetQueryKey } from "@/shared/api";
import { ActionButton } from "@/shared/kit";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/shared/ui/card";
import { Textarea } from "@/shared/ui/textarea";

type Props = {
  project: string;
  env: string;
  run: string;
  /** The data node whose new snapshot waits. */
  node: string;
  blocked: string | undefined;
  description?: ReactNode;
  children?: ReactNode;
};

/** A snapshot of a data node that waits for a person. No worker is held while it waits. */
export function ApprovalCard({ project, env, run, node, blocked, description, children }: Props) {
  const client = useQueryClient();
  const [comment, setComment] = useState("");
  const decide = useMutation({
    ...approvalDecideMutation(),
    onSuccess: async (_, { body }) => {
      toast.success(
        body.approve
          ? `${node} is approved and becomes current`
          : `${node} is rejected. The previous snapshot stays current`,
      );
      await Promise.all([
        client.invalidateQueries({ queryKey: inboxListQueryKey() }),
        client.invalidateQueries({ queryKey: runGetQueryKey({ path: { project, run }, query: { env } }) }),
      ]);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const send = (approve: boolean) =>
    decide.mutate({ path: { project, run, node }, query: { env }, body: { approve, comment } });
  return (
    <Card className="gap-4 py-5 shadow-[5px_5px_0_0_var(--warning)]">
      <CardHeader className="px-5">
        <CardTitle>
          <span className="font-mono">{node}</span> waits for an approval
        </CardTitle>
        <CardDescription>
          {description ?? "The checks have passed. Approve it to make the new snapshot current."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 px-5">
        {children}
        <Textarea
          value={comment}
          onChange={(event) => setComment(event.target.value)}
          placeholder="Comment (optional)"
          aria-label="Comment"
          rows={2}
        />
      </CardContent>
      <CardFooter className="gap-2 px-5">
        <ActionButton size="sm" blocked={blocked} disabled={decide.isPending} onClick={() => send(true)}>
          Approve
        </ActionButton>
        <ActionButton
          size="sm"
          variant="outline"
          blocked={blocked}
          disabled={decide.isPending}
          onClick={() => send(false)}
        >
          Reject
        </ActionButton>
      </CardFooter>
    </Card>
  );
}
