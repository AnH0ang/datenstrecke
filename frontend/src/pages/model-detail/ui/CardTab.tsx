import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { cn } from "cn";
import { DownloadIcon, PrinterIcon } from "lucide-react";
import { useRef } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  modelCardExportOptions,
  modelCardSetMutation,
  type ModelGetOutput,
  modelGetQueryKey,
  type Version,
} from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton, Ago, Loaded } from "@/shared/kit";
import { download } from "@/shared/lib/download";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/shared/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";
import { FieldGroup } from "@/shared/ui/field";

import { BELOW } from "../model/below";

type Props = { node: string; version: Version; card: ModelGetOutput["card"] };

/** What only a person can say about the model, beside the page that is made from it and from all that is known. */
export function CardTab({ node, version, card }: Props) {
  const { project, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const blocked = allowed("model:write");
  const text = useQuery(
    modelCardExportOptions({ path: { project, node, fingerprint: version.snapshot.fingerprint }, query }),
  );
  const save = useMutation({
    ...modelCardSetMutation(),
    onSuccess: async () => {
      toast.success("The card is saved");
      await Promise.all([
        client.invalidateQueries({ queryKey: modelGetQueryKey({ path: { project, node }, query }) }),
        text.refetch(),
      ]);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: { purpose: card.purpose, limitations: card.limitations, contact: card.contact },
    onSubmit: ({ value }) => save.mutate({ path: { project, node }, body: value }),
  });
  const page = useRef<HTMLIFrameElement>(null);
  const name = `${node}-version-${version.version}`;
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
      <Card className="gap-5 py-5">
        <CardHeader className="px-5">
          <CardTitle>About the model</CardTitle>
          <CardDescription>
            {card.editor ? (
              <>
                Last written by {card.editor}, <Ago at={card.updated_at} />
              </>
            ) : (
              "The same for all versions. It helps others decide whether they can use it"
            )}
          </CardDescription>
        </CardHeader>
        <Form form={form} className="contents">
          <CardContent className="px-5">
            <FieldGroup className="gap-4">
              <form.AppField name="purpose">
                {(field) => (
                  <field.TextAreaField
                    id="card-purpose"
                    label="Purpose"
                    rows={4}
                    disabled={Boolean(blocked)}
                    placeholder="Which decision it supports, and for whom"
                  />
                )}
              </form.AppField>
              <form.AppField name="limitations">
                {(field) => (
                  <field.TextAreaField
                    id="card-limitations"
                    label="Limitations"
                    rows={4}
                    disabled={Boolean(blocked)}
                    placeholder="Where it must not be used, and what it does not know"
                  />
                )}
              </form.AppField>
              <form.AppField name="contact">
                {(field) => (
                  <field.TextField
                    id="card-contact"
                    label="Contact"
                    maxLength={200}
                    disabled={Boolean(blocked)}
                    placeholder="Who answers questions about it"
                  />
                )}
              </form.AppField>
            </FieldGroup>
          </CardContent>
          <CardFooter className="px-5">
            <ActionButton type="submit" blocked={blocked} disabled={save.isPending}>
              Save
            </ActionButton>
          </CardFooter>
        </Form>
      </Card>
      <Card className="min-w-0 gap-4 py-5">
        <CardHeader className="px-5">
          <CardTitle>Model card, version {version.version}</CardTitle>
          <CardDescription>With its data, its metrics and its warnings, to keep beside a decision</CardDescription>
          <CardAction className={cn("flex gap-2", BELOW)}>
            <Button
              size="sm"
              variant="outline"
              disabled={!text.data}
              onClick={() => page.current?.contentWindow?.print()}
            >
              <PrinterIcon /> Print
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button size="sm" variant="outline" disabled={!text.data}>
                  <DownloadIcon /> Download
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem
                  onSelect={() =>
                    text.data && download(`${name}.html`, new Blob([text.data.html], { type: "text/html" }))
                  }
                >
                  As a page (HTML)
                </DropdownMenuItem>
                <DropdownMenuItem
                  onSelect={() =>
                    text.data && download(`${name}.md`, new Blob([text.data.markdown], { type: "text/markdown" }))
                  }
                >
                  As Markdown
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </CardAction>
        </CardHeader>
        <CardContent className="px-5">
          <Loaded query={text}>
            {({ html }) => (
              // Without scripts. `allow-modals` is what the print dialog takes.
              <iframe
                ref={page}
                title={`Model card, version ${version.version}`}
                srcDoc={html}
                sandbox="allow-same-origin allow-modals"
                className="h-[80vh] w-full rounded-md border bg-white"
              />
            )}
          </Loaded>
        </CardContent>
      </Card>
    </div>
  );
}
