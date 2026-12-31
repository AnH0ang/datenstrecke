import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { GaugeIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import {
  errorText,
  organizationDeleteMutation,
  organizationGetOptions,
  organizationListOptions,
  organizationMemberCreateMutation,
  organizationMemberDeleteMutation,
  organizationMemberInviteMutation,
  organizationMemberListOptions,
  organizationUpdateMutation,
} from "@/shared/api";
import { NameDialog } from "@/shared/form";
import { ActionButton, Confirm, Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { MemberTable } from "@/widgets/member-table";

import { LimitTiles } from "./LimitTiles";
import { LimitsSheet } from "./LimitsSheet";
import { UsageSection } from "./UsageSection";

const route = getRouteApi("/_app/organizations/$organization");

export function OrganizationPage() {
  const path = route.useParams();
  const client = useQueryClient();
  const navigate = useNavigate();
  const operator = useInstanceAllowed()("instance:admin");
  const organization = useQuery(organizationGetOptions({ path }));
  const members = useQuery(organizationMemberListOptions({ path }));
  const [open, setOpen] = useState<"name" | "limits" | "member" | "delete" | null>(null);
  const settings = {
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: organizationGetOptions({ path }).queryKey });
      void client.invalidateQueries({ queryKey: organizationMemberListOptions({ path }).queryKey });
      void client.invalidateQueries({ queryKey: organizationListOptions().queryKey });
    },
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const rename = useMutation({ ...organizationUpdateMutation(), ...settings });
  const add = useMutation({ ...organizationMemberCreateMutation(), ...settings });
  const invite = useMutation({ ...organizationMemberInviteMutation(), onError: settings.onError });
  const remove = useMutation({ ...organizationMemberDeleteMutation(), ...settings });
  const drop = useMutation({
    ...organizationDeleteMutation(),
    onSuccess: () => {
      settings.onSuccess();
      void navigate({ to: "/organizations" });
    },
    onError: settings.onError,
  });
  const close = () => setOpen(null);
  return (
    <Page>
      <Loaded query={organization}>
        {(data) => {
          const scope = "organization:update";
          const blocked = data.scopes.includes(scope) ? undefined : t`Missing scope ${scope}`;
          return (
            <>
              <PageHeader
                title={data.name}
                description={t`The people of an organization have their role in all of its projects. Datasets are shared inside of it only.`}
                actions={
                  <>
                    <ActionButton variant="outline" blocked={blocked} onClick={() => setOpen("name")}>
                      <PencilIcon /> <Trans>Rename</Trans>
                    </ActionButton>
                    {!operator && (
                      <>
                        <Button variant="outline" onClick={() => setOpen("limits")}>
                          <GaugeIcon /> <Trans>Limits</Trans>
                        </Button>
                        <Button
                          variant="outline"
                          size="icon"
                          aria-label={t`Delete the organization`}
                          onClick={() => setOpen("delete")}
                        >
                          <Trash2Icon />
                        </Button>
                      </>
                    )}
                    <ActionButton blocked={blocked} onClick={() => setOpen("member")}>
                      <PlusIcon /> <Trans>Add member</Trans>
                    </ActionButton>
                  </>
                }
              />
              <LimitTiles limits={data.limits} used={data.used} />
              <UsageSection organization={data.slug} />
              <section className="space-y-4">
                <h2 className="text-lg font-extrabold tracking-tight">
                  <Trans>Members</Trans>
                </h2>
                {members.data?.bindings.length === 0 && (
                  <p className="text-sm text-muted-foreground">
                    <Trans>Nobody has a role in the whole organization yet, only in single projects.</Trans>
                  </p>
                )}
                <Loaded query={members}>
                  {(found) => (
                    <MemberTable
                      instance
                      title={t`Add a member`}
                      data={found}
                      blocked={blocked}
                      pending={add.isPending}
                      adding={open === "member"}
                      onAdding={(next) => setOpen(next ? "member" : null)}
                      onAdd={(binding, done) =>
                        add.mutate(
                          {
                            path,
                            body: {
                              ...binding,
                              kind: binding.kind === "group" ? "group" : "person",
                              environments: "all",
                            },
                          },
                          { onSuccess: done },
                        )
                      }
                      onInvite={(binding, done) =>
                        invite.mutate({ path: { ...path, binding: binding.id } }, { onSuccess: done })
                      }
                      onRemove={(binding) => remove.mutate({ path: { ...path, binding: binding.id } })}
                    />
                  )}
                </Loaded>
              </section>
              <NameDialog
                open={open === "name"}
                onClose={close}
                title={t`Rename the organization`}
                initial={data.name}
                taken={[]}
                action={t`Rename`}
                free
                onSubmit={(name) => rename.mutate({ path, body: { name } })}
              />
              {open === "limits" && <LimitsSheet data={data} onClose={close} />}
              <Confirm
                open={open === "delete"}
                onOpenChange={close}
                title={t`Delete ${data.name}?`}
                description={t`It must have no projects any more. What it has used stays on record.`}
                action={t`Delete`}
                destructive
                onConfirm={() => drop.mutate({ path })}
              />
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
