import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import {
  errorText,
  instanceMemberCreateMutation,
  instanceMemberDeleteMutation,
  instanceMemberListOptions,
} from "@/shared/api";
import { Loaded, Page, PageHeader } from "@/shared/kit";
import { MemberTable } from "@/widgets/member-table";

export function AccessPage() {
  const allowed = useInstanceAllowed();
  const client = useQueryClient();
  const members = useQuery(instanceMemberListOptions());
  const settings = {
    onSuccess: () => void client.invalidateQueries({ queryKey: instanceMemberListOptions().queryKey }),
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const add = useMutation({ ...instanceMemberCreateMutation(), ...settings });
  const remove = useMutation({ ...instanceMemberDeleteMutation(), ...settings });
  return (
    <Page>
      <PageHeader
        title="Access"
        description="Who may create projects, manage roles and pools, and administer the instance. A role given here counts in every project."
      />
      <Loaded query={members}>
        {(data) => (
          <MemberTable
            instance
            data={data}
            blocked={allowed("instance:admin")}
            pending={add.isPending}
            onAdd={(binding, done) => add.mutate({ body: { ...binding, environments: "all" } }, { onSuccess: done })}
            onRemove={(binding) => remove.mutate({ path: { binding: binding.id } })}
          />
        )}
      </Loaded>
    </Page>
  );
}
