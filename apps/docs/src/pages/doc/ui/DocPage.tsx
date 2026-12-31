import {
  DocsBody,
  DocsDescription,
  DocsPage,
  DocsTitle,
  MarkdownCopyButton,
  ViewOptionsPopover,
} from "fumadocs-ui/layouts/notebook/page";
import { Suspense, use } from "react";

import { REPOSITORY, siteUrl } from "@/shared/config";
import { docsClient } from "@/shared/source";
import { markdown } from "@/shared/ui";

import type { PageInfo } from "../api/page";

function Content({ path, url, title, description }: PageInfo) {
  const page = docsClient.getPage(path);
  if (!page) throw new Error(`There is no page ${path}`);
  const { toc } = use(page.load());
  const Text = page.body;
  const copy = siteUrl(`${url}.md`);
  return (
    <DocsPage toc={toc}>
      <DocsTitle>{title}</DocsTitle>
      <DocsDescription>{description}</DocsDescription>
      <div className="-mt-4 flex flex-row items-center gap-2 border-b pb-6">
        <MarkdownCopyButton markdownUrl={copy} />
        <ViewOptionsPopover
          markdownUrl={copy}
          githubUrl={`${REPOSITORY}/edit/main/apps/docs/content/docs/${encodeURI(path)}`}
        />
      </div>
      <DocsBody>
        <Text components={markdown} />
      </DocsBody>
    </DocsPage>
  );
}

export function DocPage(page: PageInfo) {
  return (
    <Suspense>
      <Content {...page} />
    </Suspense>
  );
}
