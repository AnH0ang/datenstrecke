import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import {
  errorText,
  secondFactorListOptions,
  type SecondFactorListOutputAccounts,
  secondFactorTakeMutation,
} from "@/shared/api";
import { ActionButton, Ago, Confirm } from "@/shared/kit";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

/** Who signs in with a second factor, for the day when somebody has lost theirs. */
export function SecondFactorsCard() {
  const client = useQueryClient();
  const { data: session } = useSession();
  const { data } = useQuery(secondFactorListOptions());
  const [taking, setTaking] = useState<SecondFactorListOutputAccounts | null>(null);
  const take = useMutation({
    ...secondFactorTakeMutation(),
    onSuccess: () => {
      toast.success(t`The second factor is gone`);
      void client.invalidateQueries({ queryKey: secondFactorListOptions().queryKey });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  if (!data?.accounts.length) return null;
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Second factors</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>These people sign in with a password and a code. Take it away from somebody who has lost it.</Trans>
        </CardDescription>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>
              <Trans>Person</Trans>
            </TableHead>
            <TableHead>
              <Trans>Since</Trans>
            </TableHead>
            <TableHead className="w-32" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.accounts.map((account) => (
            <TableRow key={account.id} className="h-14">
              <TableCell>
                <span className="block font-bold">{account.name}</span>
                <span className="block text-xs text-muted-foreground">{account.email}</span>
              </TableCell>
              <TableCell className="text-muted-foreground">
                <Ago at={account.since} />
              </TableCell>
              <TableCell className="text-right">
                <ActionButton
                  size="sm"
                  variant="ghost"
                  blocked={
                    account.id === session?.user?.id
                      ? t`Turn yours off on the Account page, which asks for a code`
                      : undefined
                  }
                  onClick={() => setTaking(account)}
                >
                  <Trans>Take away</Trans>
                </ActionButton>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <Confirm
        open={taking !== null}
        onOpenChange={() => setTaking(null)}
        title={t`Take the second factor away from ${taking?.name ?? ""}?`}
        description={t`Their password alone is then enough to sign in. Make sure that it is really them who asks. The audit log records it.`}
        action={t`Take away`}
        destructive
        onConfirm={() => taking && take.mutate({ path: { account: taking.id } })}
      />
    </Card>
  );
}
