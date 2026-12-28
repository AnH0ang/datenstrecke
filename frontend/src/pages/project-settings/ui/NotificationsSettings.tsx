import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellIcon,
  MailIcon,
  MessageSquareIcon,
  MoreHorizontalIcon,
  PencilIcon,
  PlugZapIcon,
  PlusIcon,
  Trash2Icon,
  WebhookIcon,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { channelDeleteMutation, channelListOptions, channelTestMutation, errorText } from "@/shared/api";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { Label } from "@/shared/ui/label";
import { Sheet, SheetContent } from "@/shared/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

import { type ChannelDraft, ChannelForm, type ChannelKind } from "./ChannelForm";
import { Section } from "./Section";

const EVENTS = {
  run_failed: "A run fails",
  check_failed: "A check fails",
  check_warned: "A check warns",
  approval_waiting: "A snapshot waits for an approval",
  run_succeeded: "A run succeeds",
};
const ICONS = { slack: MessageSquareIcon, webhook: WebhookIcon, email: MailIcon };

export function NotificationsSettings() {
  const { path, branch, locked, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = channelListOptions({ path });
  const channels = useQuery(options);
  const manifest = useManifest();
  const [draft, setDraft] = useState<ChannelDraft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const rule = (manifest.value.notify ?? { when: [], to: [] }) as { when: string[]; to: string[] };
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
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
      onClick={() => setDraft({ known: false, name: "", kind: "slack", target: "", url: "" })}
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
                    <TableHead>Channel</TableHead>
                    <TableHead>Goes to</TableHead>
                    <TableHead>Last message</TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((channel) => {
                    const Icon = ICONS[channel.kind as ChannelKind];
                    return (
                      <TableRow key={channel.name} className="h-14">
                        <TableCell className="font-mono text-[0.8125rem] font-bold">{channel.name}</TableCell>
                        <TableCell>
                          <span className="flex items-center gap-2">
                            <Icon className="size-4 text-muted-foreground" /> {channel.target}
                          </span>
                        </TableCell>
                        <TableCell>
                          {channel.send_error ? (
                            <StatusBadge tone="destructive">{channel.send_error.slice(0, 60)}</StatusBadge>
                          ) : (
                            <Ago at={channel.sent_at} className="text-muted-foreground" />
                          )}
                        </TableCell>
                        <TableCell>
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${channel.name}`}>
                                <MoreHorizontalIcon />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem
                                disabled={Boolean(blocked)}
                                onSelect={() =>
                                  setDraft({
                                    known: true,
                                    name: channel.name,
                                    kind: channel.kind as ChannelKind,
                                    target: channel.kind === "email" ? channel.target : "",
                                    url: "",
                                  })
                                }
                              >
                                <PencilIcon /> Edit
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                disabled={Boolean(blocked) || test.isPending}
                                onSelect={() => test.mutate({ path: { ...path, name: channel.name } })}
                              >
                                <PlugZapIcon /> Test
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                variant="destructive"
                                disabled={Boolean(blocked)}
                                onSelect={() => setDeleting(channel.name)}
                              >
                                <Trash2Icon /> Delete
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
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
        note={
          <>
            Stored in the manifest, as a commit on <Name>{branch}</Name>. prod follows after you publish
          </>
        }
      >
        <div className="grid gap-6 sm:grid-cols-2">
          <div className="space-y-3">
            <h3 className="text-sm font-bold">When</h3>
            {Object.entries(EVENTS).map(([event, label]) => (
              <Label key={event} className="font-normal">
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
            <h3 className="text-sm font-bold">To</h3>
            {names.map((name) => (
              <Label key={name} className="font-normal">
                <Checkbox
                  checked={rule.to.includes(name)}
                  disabled={Boolean(locked) || manifest.saving}
                  onCheckedChange={(on) => change({ ...rule, to: flip(rule.to, name, on === true) })}
                />
                <span className="font-mono text-[0.8125rem]">{name}</span>
                {channels.data && !channels.data.channels.some((channel) => channel.name === name) && (
                  <StatusBadge tone="warning">No such channel yet</StatusBadge>
                )}
              </Label>
            ))}
            {!names.length && <p className="text-sm text-muted-foreground">Add a channel first.</p>}
          </div>
        </div>
      </Section>
      <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && <ChannelForm draft={draft} onClose={() => setDraft(null)} />}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={`Delete the channel ${deleting ?? ""}?`}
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
