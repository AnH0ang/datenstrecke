import { useState } from "react";

import type { Value } from "@/entities/flow";
import { FieldError } from "@datenstrecke/ui/components/field";
import { Textarea } from "@datenstrecke/ui/components/textarea";

import { bodyParse, bodyShow } from "../model/body";
import type { Common } from "./inputs";

/** The body of a request. It reaches the file when the field is left, and only once it can be read. */
export function BodyInput({
  value,
  onCommit,
  disabled,
  invalid,
  id,
}: Common & { value: Value | undefined; onCommit: (value: Value | undefined) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  const commit = () => {
    if (draft === null) return;
    const read = bodyParse(draft);
    setError(read.error ?? "");
    if (read.error !== undefined) return;
    onCommit(read.value);
    setDraft(null);
  };
  return (
    <>
      <Textarea
        id={id}
        spellCheck={false}
        rows={5}
        className="font-mono text-[0.8125rem] md:text-[0.8125rem]"
        placeholder={`filter:
  since: \${run.date}
limit: 100`}
        value={draft ?? bodyShow(value)}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        disabled={disabled}
        aria-invalid={invalid || error !== ""}
      />
      {error && <FieldError>{error}</FieldError>}
    </>
  );
}
