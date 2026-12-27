import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Textarea } from "@datenstrecke/ui/components/textarea";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { approvalDecideMutation, errorText, inboxListQueryKey, runGetQueryKey } from "@/shared/api";
import { useAppForm } from "@/shared/form";
import { ActionButton } from "@/shared/kit";

type Props = {
  project: string;
  env: string;
  run: string;
  /** The dataset whose new snapshot waits. */
  node: string;
  blocked: string | undefined;
  description?: ReactNode;
  children?: ReactNode;
};

/** A snapshot of a dataset that waits for a person. No worker is held while it waits. */
export function ApprovalCard({ project, env, run, node, blocked, description, children }: Props) {
  const client = useQueryClient();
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
  const form = useAppForm({
    defaultValues: { comment: "" },
    // Each of the two buttons says which decision it sends.
    onSubmitMeta: { approve: false },
    onSubmit: ({ value, meta }) =>
      decide.mutate({ path: { project, run, node }, query: { env }, body: { ...meta, ...value } }),
  });
  return (
    <Card className="gap-4 py-5 shadow-[4px_4px_0_0_var(--warning)]">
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
        <form.Field name="comment">
          {(field) => (
            <Textarea
              value={field.state.value}
              onChange={(event) => field.handleChange(event.target.value)}
              onBlur={field.handleBlur}
              placeholder="Comment (optional)"
              aria-label="Comment"
              rows={2}
            />
          )}
        </form.Field>
      </CardContent>
      <CardFooter className="gap-2 px-5">
        <ActionButton
          size="sm"
          blocked={blocked}
          disabled={decide.isPending}
          onClick={() => void form.handleSubmit({ approve: true })}
        >
          Approve
        </ActionButton>
        <ActionButton
          size="sm"
          variant="outline"
          blocked={blocked}
          disabled={decide.isPending}
          onClick={() => void form.handleSubmit({ approve: false })}
        >
          Reject
        </ActionButton>
      </CardFooter>
    </Card>
  );
}
