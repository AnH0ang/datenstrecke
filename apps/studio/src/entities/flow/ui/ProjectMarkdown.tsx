import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type ReactNode, useCallback } from "react";

import { useEnvironment } from "@/entities/environment/@x/flow";
import { graphGetOptions } from "@/shared/api";
import { Markdown } from "@/shared/kit";

import { linkRead } from "../model/links";

/**
 * Markdown of a project, such as a README or the description of a dataset. A relative link leads to the flow, the
 * dataset or the file that it names, and the name of a dataset or a transform in backticks is a link as well.
 */
export function ProjectMarkdown({ text, page, className }: { text: string; page?: boolean; className?: string }) {
  const { project, env, path, branch, allowed } = useEnvironment();
  const { data } = useQuery({
    ...graphGetOptions({ path, query: { ref: branch } }),
    // Most descriptions name nothing.
    enabled: /`|\]\(/.test(text) && !allowed("flow:read"),
    staleTime: 60_000,
  });
  const nodes = data?.nodes;
  const node = useCallback(
    (name: string, children: ReactNode) => {
      const found = nodes?.find((item) => item.node === name);
      if (!found) return null;
      if (found.role === "transform")
        return (
          <Link to="/projects/$project" params={{ project }} search={{ env, node: name }}>
            {children}
          </Link>
        );
      return (
        <Link
          to={found.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node"}
          params={{ project, node: name }}
          search={{ env }}
        >
          {children}
        </Link>
      );
    },
    [nodes, project, env],
  );
  const name = useCallback((code: string) => node(code, <code>{code}</code>), [node]);
  const link = useCallback(
    (href: string, children: ReactNode) => {
      const target = linkRead(href);
      if (!target) return null;
      if (target.kind === "node") return node(target.name, children);
      return target.kind === "flow" ? (
        <Link to="/projects/$project" params={{ project }} search={{ env, flow: target.flow }}>
          {children}
        </Link>
      ) : (
        <Link to="/projects/$project/files" params={{ project }} search={{ env, path: target.path }}>
          {children}
        </Link>
      );
    },
    [node, project, env],
  );
  return (
    <Markdown text={text} link={link} name={name} {...(page ? { page } : {})} {...(className ? { className } : {})} />
  );
}
