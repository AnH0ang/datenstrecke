import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontalIcon, PencilIcon, PlugZapIcon, PlusIcon, SparklesIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  type LanguageModel,
  languageModelDeleteMutation,
  languageModelListOptions,
  languageModelTestMutation,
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

import { LanguageModelForm, type ModelDraft, NEW_MODEL, type Type, TYPES } from "./LanguageModelForm";

const draftOf = ({ name, type, config, secrets, sees_rows }: LanguageModel): ModelDraft => ({
  known: true,
  secrets,
  name,
  // Nobody can edit one of another kind.
  type: type as Type,
  model: config.model,
  base_url: config.base_url ?? "",
  api_key: "",
  headers: "",
  sees_rows,
});

/** The language models that the assistant can use. */
export function AssistantSettings() {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const options = languageModelListOptions({ path });
  const models = useQuery(options);
  const [draft, setDraft] = useState<ModelDraft | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: options.queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const test = useMutation({
    ...languageModelTestMutation(),
    onSuccess: ({ ok, error }, { path: { name } }) => {
      if (ok) toast.success(t`${name} works`, { description: t`It answers and uses tools` });
      else toast.error(t`${name} does not work`, { description: error });
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({ ...languageModelDeleteMutation(), onSuccess: () => void refresh(), onError: failed });
  const blocked = allowed("connection:write");
  const add = (
    <ActionButton blocked={blocked} onClick={() => setDraft(NEW_MODEL)}>
      <PlusIcon /> <Trans>Connect a model</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Assistant`}
        description={t`The chat beside the flow uses one of these language models. It gets the parts of the flow that a question needs.`}
        actions={add}
      />
      <Loaded query={models}>
        {({ language_models: all }) =>
          all.length ? (
            <Card className="overflow-hidden py-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      <Trans>Name</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Model</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>May see rows</Trans>
                    </TableHead>
                    <TableHead>
                      <Trans>Test</Trans>
                    </TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {all.map((item) => (
                    <TableRow key={item.name} className="h-14">
                      <TableCell className="font-mono text-[0.8125rem] font-bold">{item.name}</TableCell>
                      <TableCell>
                        <div className="max-w-72 truncate font-mono text-xs">{item.config.model}</div>
                        <div className="max-w-72 truncate text-xs text-muted-foreground">
                          {item.config.base_url ||
                            (item.type === "named" ? item.config.provider : TYPES[item.type].label)}
                        </div>
                      </TableCell>
                      <TableCell>{item.sees_rows ? t`Yes` : t`No`}</TableCell>
                      <TableCell>
                        {test.isPending && test.variables.path.name === item.name ? (
                          <StatusBadge tone="neutral">
                            <Trans>Testing…</Trans>
                          </StatusBadge>
                        ) : item.tested_at ? (
                          <div className="space-y-0.5">
                            <StatusBadge tone={item.test_error ? "destructive" : "success"}>
                              {item.test_error ? t`Failed` : t`Works`}
                            </StatusBadge>
                            <div className="max-w-64 truncate text-xs text-muted-foreground" title={item.test_error}>
                              {item.test_error || <Ago at={item.tested_at} />}
                            </div>
                          </div>
                        ) : item.provided ? (
                          <span className="text-xs text-muted-foreground">
                            <Trans>Provided by the installation</Trans>
                          </span>
                        ) : (
                          <StatusBadge tone="neutral">
                            <Trans>Not tested</Trans>
                          </StatusBadge>
                        )}
                      </TableCell>
                      <TableCell>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon-sm" aria-label={t`Actions for ${item.name}`}>
                              <MoreHorizontalIcon />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            {!item.provided && (
                              <DropdownMenuItem disabled={Boolean(blocked)} onSelect={() => setDraft(draftOf(item))}>
                                <PencilIcon /> <Trans>Edit</Trans>
                              </DropdownMenuItem>
                            )}
                            <DropdownMenuItem
                              disabled={Boolean(blocked) || test.isPending}
                              onSelect={() => test.mutate({ path: { ...path, name: item.name } })}
                            >
                              <PlugZapIcon /> <Trans>Test</Trans>
                            </DropdownMenuItem>
                            {!item.provided && (
                              <DropdownMenuItem
                                variant="destructive"
                                disabled={Boolean(blocked)}
                                onSelect={() => setDeleting(item.name)}
                              >
                                <Trash2Icon /> <Trans>Delete</Trans>
                              </DropdownMenuItem>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : (
            <EmptyState icon={SparklesIcon} title={t`No model yet`} action={add}>
              <Trans>
                Connect OpenAI, Anthropic, or any server that speaks the API of OpenAI, such as Ollama or vLLM on your
                own machine.
              </Trans>
            </EmptyState>
          )
        }
      </Loaded>
      <Sheet open={draft !== null} onOpenChange={(next) => !next && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && (
            <LanguageModelForm
              draft={draft}
              onClose={() => setDraft(null)}
              onSaved={(name) => {
                setDraft(null);
                void refresh();
                // Whether the key and the model are right shows only when somebody asks it something.
                test.mutate({ path: { ...path, name } });
              }}
            />
          )}
        </SheetContent>
      </Sheet>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete the model ${deleting ?? ""}?`}
        description={t`The assistant can't use it any more, and its key is deleted. Conversations stay.`}
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { ...path, name: deleting } })}
      />
    </Page>
  );
}
