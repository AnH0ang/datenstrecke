import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { BellRingIcon, MoreHorizontalIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import { ActionButton, EmptyState, Loading, Name, StatusBadge } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardDescription, CardFooter, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Sheet, SheetContent } from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { eventTitle, notifyOf, type Rule, rulesOf } from "../model/rules";
import { RuleForm } from "./RuleForm";

/** The rules of the branch, one per row. A form changes one of them with one commit. */
export function RuleList({ channels }: { channels: string[] | undefined }) {
  const { branch, locked } = useEnvironment();
  const manifest = useManifest();
  const rules = rulesOf(manifest.value.notify);
  /** The place of the rule that is open. The one behind the last is a new one. */
  const [open, setOpen] = useState<number | null>(null);
  const save = (message: string, next: Rule[]) =>
    manifest.change(
      message,
      (files) => manifestSet(files, ["notify"], notifyOf(next)),
      () => setOpen(null),
    );
  const add = (
    <ActionButton size="sm" variant="outline" blocked={locked} onClick={() => setOpen(rules.length)}>
      <PlusIcon /> <Trans>Add rule</Trans>
    </ActionButton>
  );
  return (
    <Card className="gap-0 overflow-hidden py-0">
      <CardHeader className="px-5 py-4">
        <CardTitle>
          <Trans>Rules</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>Which events of prod go to which channels. A problem that goes on is told once.</Trans>
        </CardDescription>
        {rules.length > 0 && <CardAction>{add}</CardAction>}
      </CardHeader>
      {rules.length ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                <Trans>When</Trans>
              </TableHead>
              <TableHead>
                <Trans>Send to</Trans>
              </TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rules.map((rule, index) => (
              <TableRow key={index} className="h-14">
                <TableCell className="whitespace-normal">
                  <div className="flex flex-wrap gap-1.5">
                    {rule.when.map((event) => (
                      <Badge key={event} variant="secondary" className="font-normal">
                        {eventTitle(event)}
                      </Badge>
                    ))}
                  </div>
                </TableCell>
                <TableCell className="whitespace-normal">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                    {rule.to.map((name) => (
                      <span key={name} className="flex items-center gap-2">
                        <span className="font-mono text-[0.8125rem]">{name}</span>
                        {channels && !channels.includes(name) && (
                          <StatusBadge tone="warning">
                            <Trans>No such channel yet</Trans>
                          </StatusBadge>
                        )}
                      </span>
                    ))}
                  </div>
                </TableCell>
                <TableCell>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon-sm" aria-label={t`Actions for rule ${index + 1}`}>
                        <MoreHorizontalIcon />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem disabled={Boolean(locked)} onSelect={() => setOpen(index)}>
                        <PencilIcon /> <Trans>Edit</Trans>
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        variant="destructive"
                        disabled={Boolean(locked) || manifest.saving}
                        onSelect={() =>
                          save(
                            "Delete a rule for notifications",
                            rules.filter((_, at) => at !== index),
                          )
                        }
                      >
                        <Trash2Icon /> <Trans>Delete</Trans>
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : manifest.query.isPending ? (
        <div className="p-5">
          <Loading rows={1} />
        </div>
      ) : (
        <EmptyState icon={BellRingIcon} title={t`No rules yet`} action={add} className="">
          <Trans>Without a rule, nobody hears about prod. Start with failed runs and checks.</Trans>
        </EmptyState>
      )}
      <CardFooter className="border-t bg-muted px-5 py-3 text-sm text-muted-foreground [.border-t]:pt-3">
        <span>
          <Trans>
            Stored in the manifest on <Name>{branch}</Name>. prod follows after you publish.
          </Trans>
        </span>
      </CardFooter>
      <Sheet open={open !== null} onOpenChange={(shown) => !shown && setOpen(null)}>
        <SheetContent className="sm:max-w-120">
          {open !== null && (
            <RuleForm
              rule={rules[open] ?? { when: [], to: [] }}
              fresh={open >= rules.length}
              channels={channels ?? []}
              saving={manifest.saving}
              onSave={(rule) =>
                save(
                  open < rules.length ? "Change a rule for notifications" : "Add a rule for notifications",
                  open < rules.length ? rules.map((other, at) => (at === open ? rule : other)) : [...rules, rule],
                )
              }
              onClose={() => setOpen(null)}
            />
          )}
        </SheetContent>
      </Sheet>
    </Card>
  );
}
