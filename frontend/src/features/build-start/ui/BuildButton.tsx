import { t } from "@lingui/core/macro";
import { PlayIcon } from "lucide-react";
import { type ComponentProps, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { ActionButton } from "@/shared/kit";

import type { BuildRequest } from "../model/request";
import { BuildDialog } from "./BuildDialog";

type Props = Pick<ComponentProps<typeof ActionButton>, "size" | "variant" | "className"> & {
  targets?: string[];
  title?: string;
  label?: string;
};

export function BuildButton({ targets = [], title, label = t`Build`, ...button }: Props) {
  const { allowed } = useEnvironment();
  const [request, setRequest] = useState<BuildRequest | null>(null);
  return (
    <>
      <ActionButton
        blocked={allowed("run:read")}
        onClick={() => setRequest({ targets, ...(title ? { title } : {}) })}
        {...button}
      >
        <PlayIcon /> {label}
      </ActionButton>
      <BuildDialog request={request} onClose={() => setRequest(null)} />
    </>
  );
}
