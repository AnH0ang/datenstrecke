import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellIcon, MoreHorizontalIcon, PencilIcon, PlugZapIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { useManifest } from "@/features/file-save";
import {
  channelDeleteMutation,
  channelListOptions,
  channelTestMutation,
  errorText,
  reportListOptions,
} from "@/shared/api";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Sheet, SheetContent } from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { CHANNEL_KINDS, type ChannelKind } from "../model/channel-kinds";
import { rulesOf } from "../model/rules";
import { type ChannelDraft, ChannelForm } from "./ChannelForm";
import { RuleList } from "./RuleList";

export function NotificationsSettings() {
  const { path, branch, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = channelListOptions({ path });
  const channels = useQuery(options);
  const manifest = useManifest();
  const [draft, setDraft] = useState<ChannelDraft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const rules = rulesOf(manifest.value.notify);
  const reports = useQuery(reportListOptions({ path, query: { ref: branch } }));
  const sent = reports.data?.reports.find((report) => report.send_to.includes(deleting ?? ""));
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const test = useMutation({
    ...channelTestMutation(),
    onSuccess: (channel) => {
      if (channel.send_error) toast.error(t`The message did not arrive`, { description: channel.send_error });
      else toast.success(t`A test message is on its way to ${channel.name}`);
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({ ...channelDeleteMutation(), onSuccess: () => void refresh(), onError: failed });
  const blocked = allowed("connection:write");
  const add = (
    <ActionButton
      blocked={blocked}
      onClick={() => setDraft({ known: false, name: "", kind: "slack", target: "", url: "" })}
    >
      <PlusIcon /> <Trans>Add channel</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Notifications`}
        description={t`Channels are stored on the server. The rules that use them are part of the manifest.`}
        actions={add}
      />
      <div data-guide="notifications">
        <Loaded query={channels} rows={2}>
          {({ channels: all }) =>
            all.length ? (
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>
                        <Trans>Channel</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Goes to</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Last message</Trans>
                      </TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {all.map((channel) => {
                      const { icon: Icon, label } = CHANNEL_KINDS[channel.kind as ChannelKind];
                      return (
                        <TableRow key={channel.name} className="h-14">
                          <TableCell className="font-mono text-[0.8125rem] font-bold">{channel.name}</TableCell>
                          <TableCell>
                            <span className="flex items-center gap-2">
                              <Icon className="size-4 text-muted-foreground" /> {label} · {channel.target}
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
                                <Button variant="ghost" size="icon-sm" aria-label={t`Actions for ${channel.name}`}>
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
                                  <PencilIcon /> <Trans>Edit</Trans>
                                </DropdownMenuItem>
                                <DropdownMenuItem
                                  disabled={Boolean(blocked) || test.isPending}
                                  onSelect={() => test.mutate({ path: { ...path, name: channel.name } })}
                                >
                                  <PlugZapIcon /> <Trans>Test</Trans>
                                </DropdownMenuItem>
                                <DropdownMenuItem
                                  variant="destructive"
                                  disabled={Boolean(blocked)}
                                  onSelect={() => setDeleting(channel.name)}
                                >
                                  <Trash2Icon /> <Trans>Delete</Trans>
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
              <EmptyState icon={BellIcon} title={t`No channels yet`} action={add}>
                <Trans>
                  A failed run or check should reach a person. Send it to Slack, Teams or Discord, to a webhook or by
                  e-mail.
                </Trans>
              </EmptyState>
            )
          }
        </Loaded>
      </div>
      <RuleList channels={channels.data?.channels.map((channel) => channel.name)} />
      <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && <ChannelForm draft={draft} onClose={() => setDraft(null)} />}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete the channel ${deleting ?? ""}?`}
        description={
          rules.some((rule) => rule.to.includes(deleting ?? ""))
            ? t`A rule below still names it, so its messages go nowhere.`
            : sent
              ? t`The report ${sent.title} still goes to it, and then goes nowhere.`
              : t`No rule and no report on this branch uses it.`
        }
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { ...path, name: deleting } })}
      />
    </Page>
  );
}
