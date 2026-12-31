import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { isToday, isYesterday } from "date-fns";
import { MessagesSquareIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  conversationListInfiniteOptions,
  type ConversationListOutput,
  conversationListQueryKey,
  conversationUpdateMutation,
  cursorPages,
  errorText,
} from "@/shared/api";
import { NameDialog } from "@/shared/form";
import { Ago, Confirm, EmptyState, IconButton, Loaded } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";

import type { Assistant } from "../model/use-assistant";

const dayOf = ({ updated_at: at }: ConversationListOutput) =>
  isToday(at) ? t`Today` : isYesterday(at) ? t`Yesterday` : t`Earlier`;
const titleOf = ({ title }: ConversationListOutput) => title || t`Chat without a name`;

/** Every chat of the person about this project, in the place of the one that is open. */
export function ChatList({ assistant }: { assistant: Assistant }) {
  const { path } = useEnvironment();
  const client = useQueryClient();
  const [naming, setNaming] = useState<ConversationListOutput | null>(null);
  const [deleting, setDeleting] = useState<ConversationListOutput | null>(null);
  const chats = useInfiniteQuery({
    ...conversationListInfiniteOptions({ path }),
    ...cursorPages,
    select: ({ pages }) => pages.flatMap((page) => page.results),
  });
  const rename = useMutation({
    ...conversationUpdateMutation(),
    onSuccess: () => void client.invalidateQueries({ queryKey: conversationListQueryKey({ path }) }),
    onError: (error) => toast.error(t`The chat could not be renamed`, { description: errorText(error) }),
  });
  return (
    <section className="flex h-full min-h-0 flex-col" aria-label={t`Chats`}>
      <div className="min-h-0 flex-1 space-y-4 overflow-auto p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-bold">
            <Trans>Chats</Trans>
          </h2>
          <Button size="sm" variant="outline" disabled={assistant.busy} onClick={assistant.begin}>
            <PlusIcon /> <Trans>New chat</Trans>
          </Button>
        </div>
        {assistant.busy && (
          <p className="text-xs text-muted-foreground">
            <Trans>The assistant still answers. Stop it, or wait until it is done, to open another chat.</Trans>
          </p>
        )}
        <Loaded query={chats} rows={4}>
          {(all) =>
            all.length ? (
              [...Map.groupBy(all, dayOf)].map(([day, items]) => (
                <div key={day} className="space-y-1">
                  <h3 className="text-xs text-muted-foreground">{day}</h3>
                  <ul>
                    {items.map((item) => (
                      <li
                        key={item.id}
                        aria-current={item.id === assistant.id}
                        className="flex items-center rounded-md border border-transparent pr-1 hover:bg-accent aria-current:border-border aria-current:on-main"
                      >
                        <button
                          type="button"
                          className="min-w-0 flex-1 px-2 py-1.5 text-left text-sm disabled:opacity-60"
                          disabled={assistant.busy && item.id !== assistant.id}
                          onClick={() => assistant.open(item.id)}
                        >
                          <span className="block truncate" title={titleOf(item)}>
                            {titleOf(item)}
                          </span>
                          <Ago at={item.updated_at} className="text-xs text-muted-foreground" />
                        </button>
                        <IconButton label={t`Rename`} onClick={() => setNaming(item)}>
                          <PencilIcon />
                        </IconButton>
                        <IconButton
                          label={t`Delete`}
                          disabled={assistant.busy && item.id === assistant.id}
                          onClick={() => setDeleting(item)}
                        >
                          <Trash2Icon />
                        </IconButton>
                      </li>
                    ))}
                  </ul>
                </div>
              ))
            ) : (
              <EmptyState icon={MessagesSquareIcon} title={t`No chats yet`} className="border-0">
                <Trans>Every question starts one, or goes on with the one that is open.</Trans>
              </EmptyState>
            )
          }
        </Loaded>
        {chats.hasNextPage && (
          <Button
            size="sm"
            variant="outline"
            disabled={chats.isFetchingNextPage}
            onClick={() => void chats.fetchNextPage()}
          >
            <Trans>Show older chats</Trans>
          </Button>
        )}
      </div>
      <p className="border-t px-4 py-2 text-xs text-muted-foreground">
        <Trans>Only you can read your chats.</Trans>
      </p>
      <NameDialog
        open={naming !== null}
        onClose={() => setNaming(null)}
        title={t`Rename this chat`}
        initial={naming?.title ?? ""}
        taken={[]}
        free
        action={t`Rename`}
        onSubmit={(title) => naming && rename.mutate({ path: { ...path, conversation: naming.id }, body: { title } })}
      />
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete this chat?`}
        description={t`“${deleting ? titleOf(deleting) : ""}” and its answers are gone for good. What it changed in the flow stays.`}
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && assistant.remove(deleting.id)}
      />
    </section>
  );
}
