import { t } from "@lingui/core/macro";

import { branchKey } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import { UnsavedGuard } from "@/shared/kit";

/** The open flow survives a visit to other pages, but not to another branch or project, whose flow takes its place. */
export function UnsavedFlow() {
  const key = useFlowDocument((state) => state.key);
  const unsaved = useFlowDocument(({ base, files }) => changedFiles(base, files).length > 0);
  const [project = "", branch = ""] = key.split("@");
  return (
    <UnsavedGuard
      unsaved={unsaved}
      warning={(next) => {
        if (!next.params.project || branchKey(next) === key) return false;
        const [other = "", name = ""] = branchKey(next).split("@");
        return other === project
          ? t`The edits on ${branch} are not saved. Switching to ${name} discards them.`
          : t`The edits on ${branch} of ${project} are not saved. Switching to ${other} discards them.`;
      }}
      action={t`Discard and switch`}
      onDiscard={() => useFlowDocument.getState().discard()}
    />
  );
}
