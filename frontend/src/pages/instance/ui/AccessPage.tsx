import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import {
  errorText,
  instanceMemberCreateMutation,
  instanceMemberDeleteMutation,
  instanceMemberInviteMutation,
  instanceMemberListOptions,
} from "@/shared/api";
import { ActionButton, Loaded, Page, PageHeader } from "@/shared/kit";
import { MemberTable } from "@/widgets/member-table";

import { SecondFactorsCard } from "./SecondFactorsCard";

export function AccessPage() {
  const allowed = useInstanceAllowed();
  const client = useQueryClient();
  const members = useQuery(instanceMemberListOptions());
  const [adding, setAdding] = useState(false);
  const settings = {
    onSuccess: () => void client.invalidateQueries({ queryKey: instanceMemberListOptions().queryKey }),
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const add = useMutation({ ...instanceMemberCreateMutation(), ...settings });
  const invite = useMutation({ ...instanceMemberInviteMutation(), onError: settings.onError });
  const remove = useMutation({ ...instanceMemberDeleteMutation(), ...settings });
  return (
    <Page>
      <PageHeader
        title={t`Access`}
        description={t`Who may create projects, manage roles and pools, and administer the instance. A role given here counts in every project.`}
        actions={
          <ActionButton blocked={allowed("instance:admin")} onClick={() => setAdding(true)}>
            <PlusIcon /> <Trans>Add access</Trans>
          </ActionButton>
        }
      />
      <Loaded query={members}>
        {(data) => (
          <MemberTable
            instance
            data={data}
            blocked={allowed("instance:admin")}
            pending={add.isPending}
            adding={adding}
            onAdding={setAdding}
            onAdd={(binding, done) => add.mutate({ body: { ...binding, environments: "all" } }, { onSuccess: done })}
            onInvite={(binding, done) => invite.mutate({ path: { binding: binding.id } }, { onSuccess: done })}
            onRemove={(binding) => remove.mutate({ path: { binding: binding.id } })}
          />
        )}
      </Loaded>
      <SecondFactorsCard />
    </Page>
  );
}
