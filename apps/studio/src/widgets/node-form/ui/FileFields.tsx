import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { FileSearchIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import type { FlowNode, Value } from "@/entities/flow";
import { fileLookOptions } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { Switch } from "@datenstrecke/ui/components/switch";

import { lookApply } from "../model/file-look";
import { type FileOption, fileOptionSet } from "../model/file-options";
import { FieldRow } from "./FieldRow";
import { FileLookDialog } from "./FileLookDialog";
import { Choice, TextInput } from "./inputs";

type Props = {
  node: FlowNode;
  fields: FileOption[];
  options: Value;
  onChange: (options: Value) => void;
  disabled?: boolean | undefined;
};

/** The names of the sheets, which are looked up when somebody opens the list. */
function SheetField({ node, field, options, onChange, disabled, id }: Props & { field: FileOption; id: string }) {
  const { project, query, allowed } = useEnvironment();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    ...fileLookOptions({
      path: { project, name: textOf(node.value.connection) },
      query: { ...query, path: textOf(node.value.path) },
    }),
    enabled: open && !node.writer && textOf(node.value.path) !== "" && !allowed("dataset:preview"),
    retry: false,
  });
  return (
    <Combobox
      free
      id={id}
      value={field.read(options)}
      onOpen={() => setOpen(true)}
      onChange={(next) => onChange(fileOptionSet(options, field, next === data?.sheets[0] ? "" : next))}
      options={(data?.sheets ?? []).map((value) => ({ value }))}
      placeholder={t`The first one`}
      disabled={disabled}
    />
  );
}

/** How a file is written: the settings that its format needs, and a look into the file that finds them. */
export function FileFields(props: Props) {
  const { node, fields, options, onChange, disabled } = props;
  const { allowed } = useEnvironment();
  const [looking, setLooking] = useState(false);
  const path = textOf(node.value.path);
  const change = (field: FileOption) => (value: string) => onChange(fileOptionSet(options, field, value));
  /** Short ones stand side by side, so that the form stays short. */
  const short = fields.filter((field) => field.kind === "choice" || field.kind === "number");
  const long = fields.filter((field) => !short.includes(field));
  const control = (field: FileOption) => {
    const id = `${node.name}-${field.id}`;
    return (
      <FieldRow key={field.id} id={id} label={field.label} hint={field.hint}>
        {field.kind === "choice" ? (
          <Choice
            id={id}
            value={field.read(options)}
            options={field.choices}
            onChange={change(field)}
            disabled={disabled}
          />
        ) : field.kind === "switch" ? (
          <Switch
            id={id}
            checked={field.read(options) === "on"}
            onCheckedChange={(on) => change(field)(on ? "on" : "")}
            disabled={disabled ?? false}
          />
        ) : field.kind === "sheet" ? (
          <SheetField {...props} field={field} id={id} />
        ) : (
          <TextInput
            id={id}
            value={field.read(options)}
            onCommit={(next) => change(field)(next.trim())}
            disabled={disabled}
            {...(field.kind === "number" ? { type: "number" } : {})}
            {...(field.placeholder ? { placeholder: field.placeholder } : {})}
          />
        )}
      </FieldRow>
    );
  };
  if (!fields.length) return null;
  return (
    <>
      {short.length > 0 && (
        <div className={cn("grid gap-4", short.length > 1 && "grid-cols-2")}>{short.map(control)}</div>
      )}
      {long.map(control)}
      {!node.writer && !disabled && path && node.value.request === undefined && !allowed("dataset:preview") && (
        <>
          <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => setLooking(true)}>
            <FileSearchIcon /> <Trans>Look into the file</Trans>
          </Button>
          <FileLookDialog
            connection={textOf(node.value.connection)}
            path={path}
            sheet={textOf(options.sheet_name)}
            open={looking}
            onOpenChange={setLooking}
            onUse={(look) => onChange(lookApply(options, look))}
          />
        </>
      )}
    </>
  );
}
