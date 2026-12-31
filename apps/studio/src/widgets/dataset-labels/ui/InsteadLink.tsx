import { Link } from "@tanstack/react-router";

import { useEnvironment } from "@/entities/environment";

/** Leads to what replaces a deprecated dataset. A model is replaced by a model. */
export function InsteadLink({ kind, instead }: { kind: string; instead: string }) {
  const { project, env } = useEnvironment();
  return (
    <Link
      to={kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node"}
      params={{ project, node: instead }}
      search={{ env }}
      className="font-mono text-[0.8125rem] text-info-ink hover:underline"
    >
      {instead}
    </Link>
  );
}
