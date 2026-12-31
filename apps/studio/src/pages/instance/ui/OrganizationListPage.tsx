import { t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import { errorText, organizationCreateMutation, organizationListOptions } from "@/shared/api";
import { every, Form, organizationKey, required, useAppForm } from "@/shared/form";
import { ActionButton, Loaded, Page, PageHeader } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { FieldGroup } from "@datenstrecke/ui/components/field";

export function OrganizationListPage() {
  const allowed = useInstanceAllowed();
  const organizations = useQuery(organizationListOptions());
  const [creating, setCreating] = useState(false);
  const blocked = allowed("instance:admin");
  return (
    <Page>
      <PageHeader
        title={t`Organizations`}
        description={t`An organization holds the projects of a company or a team, its people, and how much it may use.`}
        actions={
          !blocked && (
            <ActionButton blocked={blocked} onClick={() => setCreating(true)}>
              <PlusIcon /> <Trans>New organization</Trans>
            </ActionButton>
          )
        }
      />
      <Loaded query={organizations}>
        {({ organizations: all }) =>
          all.length ? (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {all.map((item) => (
                <Card key={item.slug} className="relative py-5 hover:bg-accent">
                  <CardHeader className="px-5">
                    <CardTitle className="truncate">
                      <Link
                        to="/organizations/$organization"
                        params={{ organization: item.slug }}
                        className="after:absolute after:inset-0"
                      >
                        {item.name}
                      </Link>
                    </CardTitle>
                    <CardDescription>
                      <span className="font-mono text-xs">{item.slug}</span>
                      {" · "}
                      <Plural value={item.projects} one="# project" other="# projects" />
                    </CardDescription>
                  </CardHeader>
                </Card>
              ))}
            </div>
          ) : (
            <p className="py-12 text-center text-sm text-muted-foreground">
              <Trans>You have a role in single projects, and in no organization as a whole.</Trans>
            </p>
          )
        }
      </Loaded>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <NewOrganization onClose={() => setCreating(false)} />
        </DialogContent>
      </Dialog>
    </Page>
  );
}

/** It is there only while the dialog is open, so it starts empty every time. */
function NewOrganization({ onClose }: { onClose: () => void }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const create = useMutation({
    ...organizationCreateMutation(),
    onSuccess: ({ slug }) => {
      void client.invalidateQueries({ queryKey: organizationListOptions().queryKey });
      onClose();
      void navigate({ to: "/organizations/$organization", params: { organization: slug } });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: { name: "", slug: "" },
    onSubmit: ({ value }) => create.mutate({ body: value }),
  });
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>New organization</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>Add its first administrator afterwards. That person can invite everybody else.</Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="gap-5">
        <form.AppField name="name" validators={{ onSubmit: required }}>
          {(field) => <field.TextField id="name" label={t`Name`} placeholder="Acme GmbH" autoFocus />}
        </form.AppField>
        <form.AppField name="slug" validators={{ onSubmit: every(required, organizationKey) }}>
          {(field) => (
            <field.TextField
              id="slug"
              label={t`Key`}
              description={t`A part of its address. It cannot be changed later.`}
              placeholder="acme"
              className="font-mono"
            />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={create.isPending}>
          <Trans>Create</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
