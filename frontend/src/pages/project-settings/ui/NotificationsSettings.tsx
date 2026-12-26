import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellIcon, MailIcon, MessageSquareIcon, PlusIcon, WebhookIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import {
  channelDeleteMutation,
  channelListOptions,
  channelSetMutation,
  channelTestMutation,
  errorText,
} from "@/shared/api";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { Section } from "./Section";

const EVENTS = {
  run_failed: "A run fails",
  check_failed: "A check fails",
  approval_waiting: "A snapshot waits for an approval",
  run_succeeded: "A run succeeds",
};
const ICONS = { slack: MessageSquareIcon, webhook: WebhookIcon, email: MailIcon };
type Kind = keyof typeof ICONS;

export function NotificationsSettings() {
  const { path, branch, locked, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = channelListOptions({ path });
  const channels = useQuery(options);
  const manifest = useManifest();
  const [draft, setDraft] = useState<{ known: boolean; name: string; kind: Kind; target: string; url: string } | null>(
    null,
  );
  const [deleting, setDeleting] = useState<string | null>(null);
  const rule = (manifest.value.notify ?? { when: [], to: [] }) as { when: string[]; to: string[] };
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const save = useMutation({
    ...channelSetMutation(),
    onSuccess: () => {
      setDraft(null);
      void refresh();
    },
  });
  const test = useMutation({
    ...channelTestMutation(),
    onSuccess: (channel) => {
      if (channel.send_error) toast.error("The message did not arrive", { description: channel.send_error });
      else toast.success(`A test message is on its way to ${channel.name}`);
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({ ...channelDeleteMutation(), onSuccess: () => void refresh(), onError: failed });
  const blocked = allowed("connection:write");
  const change = (next: { when: string[]; to: string[] }) =>
    manifest.change("Change the notifications", (files) =>
      manifestSet(files, ["notify"], next.when.length || next.to.length ? next : undefined),
    );
  const flip = (list: string[], item: string, on: boolean) =>
    on ? [...list, item] : list.filter((other) => other !== item);
  const names = [...new Set([...(channels.data?.channels ?? []).map((channel) => channel.name), ...rule.to])];
  const add = (
    <ActionButton
      blocked={blocked}
      onClick={() => {
        save.reset();
        setDraft({ known: false, name: "", kind: "slack", target: "", url: "" });
      }}
    >
      <PlusIcon /> Add channel
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Notifications"
        description="Channels are stored on the server. The rule that uses them is part of the manifest."
        actions={add}
      />
      <Loaded query={channels} rows={2}>
        {({ channels: all }) =>
          all.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="pl-5">Channel</TableHead>
                    <TableHead>Goes to</TableHead>
                    <TableHead>Last message</TableHead>
                    <TableHead className="w-48" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((channel) => {
                    const Icon = ICONS[channel.kind as Kind];
                    return (
                      <TableRow key={channel.name} className="h-12">
                        <TableCell className="pl-5 font-mono text-[13px] font-medium">{channel.name}</TableCell>
                        <TableCell>
                          <span className="flex items-center gap-2">
                            <Icon className="size-4 text-muted-foreground" /> {channel.target}
                          </span>
                        </TableCell>
                        <TableCell>
                          {channel.send_error ? (
                            <StatusBadge tone="destructive" className="tracking-normal normal-case">
                              {channel.send_error.slice(0, 60)}
                            </StatusBadge>
                          ) : (
                            <Ago at={channel.sent_at} className="text-muted-foreground" />
                          )}
                        </TableCell>
                        <TableCell className="pr-4 text-right whitespace-nowrap">
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={Boolean(blocked) || test.isPending}
                            onClick={() => test.mutate({ path: { ...path, name: channel.name } })}
                          >
                            Test
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={Boolean(blocked)}
                            onClick={() =>
                              setDraft({
                                known: true,
                                name: channel.name,
                                kind: channel.kind as Kind,
                                target: channel.kind === "email" ? channel.target : "",
                                url: "",
                              })
                            }
                          >
                            Edit
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={Boolean(blocked)}
                            onClick={() => setDeleting(channel.name)}
                          >
                            Delete
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={BellIcon} title="No channels yet" action={add}>
              A failed run or check should reach a person. Send it to Slack, to a webhook or by e-mail.
            </EmptyState>
          )
        }
      </Loaded>
      <Section
        title="Send when something happens in prod"
        note={`Stored in the manifest, as a commit on ${branch}. prod follows after you publish`}
      >
        <div className="grid gap-6 sm:grid-cols-2">
          <div className="space-y-3">
            <h3 className="text-sm font-medium">When</h3>
            {Object.entries(EVENTS).map(([event, label]) => (
              <Label key={event} className="text-sm font-normal tracking-normal normal-case">
                <Checkbox
                  checked={rule.when.includes(event)}
                  disabled={Boolean(locked) || manifest.saving}
                  onCheckedChange={(on) => change({ ...rule, when: flip(rule.when, event, on === true) })}
                />
                {label}
              </Label>
            ))}
          </div>
          <div className="space-y-3">
            <h3 className="text-sm font-medium">To</h3>
            {names.map((name) => (
              <Label key={name} className="text-sm font-normal tracking-normal normal-case">
                <Checkbox
                  checked={rule.to.includes(name)}
                  disabled={Boolean(locked) || manifest.saving}
                  onCheckedChange={(on) => change({ ...rule, to: flip(rule.to, name, on === true) })}
                />
                <span className="font-mono text-[13px]">{name}</span>
                {channels.data && !channels.data.channels.some((channel) => channel.name === name) && (
                  <StatusBadge tone="warning">no such channel yet</StatusBadge>
                )}
              </Label>
            ))}
            {!names.length && <p className="text-sm text-muted-foreground">Add a channel first.</p>}
          </div>
        </div>
      </Section>
      <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <SheetContent className="data-[side=right]:sm:max-w-[480px]">
          {draft && (
            <form
              className="flex h-full flex-col"
              onSubmit={(event) => {
                event.preventDefault();
                save.mutate({
                  path: { ...path, name: draft.name },
                  body: { kind: draft.kind, target: draft.target, url: draft.url },
                });
              }}
            >
              <SheetHeader>
                <SheetTitle>
                  {draft.known ? (
                    <>
                      Edit <span className="font-mono">{draft.name}</span>
                    </>
                  ) : (
                    "Add a channel"
                  )}
                </SheetTitle>
                <SheetDescription>
                  A webhook may also start something, such as a retraining when data drifts.
                </SheetDescription>
              </SheetHeader>
              <FieldGroup className="flex-1 overflow-auto px-8">
                <Field>
                  <FieldLabel htmlFor="channel-name">Name</FieldLabel>
                  <Input
                    id="channel-name"
                    required
                    pattern="[a-z][a-z0-9_\-]*"
                    disabled={draft.known}
                    value={draft.name}
                    onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                    className="font-mono"
                    placeholder="ml-alerts"
                  />
                </Field>
                <Field>
                  <FieldLabel>Kind</FieldLabel>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    value={draft.kind}
                    onValueChange={(kind) => kind && setDraft({ ...draft, kind: kind as Kind })}
                  >
                    <ToggleGroupItem value="slack">Slack</ToggleGroupItem>
                    <ToggleGroupItem value="webhook">Webhook</ToggleGroupItem>
                    <ToggleGroupItem value="email">E-mail</ToggleGroupItem>
                  </ToggleGroup>
                </Field>
                {draft.kind === "email" ? (
                  <Field>
                    <FieldLabel htmlFor="channel-target">Address</FieldLabel>
                    <Input
                      id="channel-target"
                      type="email"
                      required
                      value={draft.target}
                      onChange={(event) => setDraft({ ...draft, target: event.target.value })}
                    />
                  </Field>
                ) : (
                  <Field>
                    <FieldLabel htmlFor="channel-url">Webhook address</FieldLabel>
                    <Input
                      id="channel-url"
                      type="url"
                      required={!draft.known}
                      autoComplete="off"
                      value={draft.url}
                      onChange={(event) => setDraft({ ...draft, url: event.target.value })}
                      placeholder={draft.known ? "Unchanged" : "https://hooks.slack.com/services/…"}
                    />
                    <FieldDescription>
                      Whoever has it can post, so it is stored encrypted and only its host is shown.
                    </FieldDescription>
                  </Field>
                )}
                {save.isError && <FieldError>{errorText(save.error)}</FieldError>}
              </FieldGroup>
              <SheetFooter className="flex-row justify-end">
                <Button type="submit" disabled={save.isPending}>
                  Save
                </Button>
              </SheetFooter>
            </form>
          )}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          <>
            Delete the channel <span className="font-mono">{deleting}</span>?
          </>
        }
        description={
          rule.to.includes(deleting ?? "")
            ? "The rule below still names it, so its messages go nowhere."
            : "No rule on this branch uses it."
        }
        action="Delete"
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { ...path, name: deleting } })}
      />
    </Page>
  );
}
