import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { languageModelListOptions } from "@/shared/api";
import { useStored } from "@/shared/lib/storage";

/** The language models of the project, and the one that the person talks to. */
export function useLanguageModel(enabled: boolean) {
  const { project, path } = useEnvironment();
  const [wanted, setWanted] = useStored(`assistant-model:${project}`, "");
  const listed = useQuery({ ...languageModelListOptions({ path }), enabled });
  const models = listed.data?.language_models ?? [];
  return { listed, models, model: models.find((item) => item.name === wanted) ?? models[0], setWanted };
}
