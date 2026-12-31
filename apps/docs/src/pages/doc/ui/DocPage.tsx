import { DocsBody, DocsDescription, DocsPage, DocsTitle } from "fumadocs-ui/layouts/notebook/page";
import { Suspense, use } from "react";

import { SITE, siteUrl } from "@/shared/config";
import { docsClient } from "@/shared/content";
import { markdown } from "@/shared/ui";

import type { PageInfo } from "@/shared/source";
import { ApiPage } from "./ApiPage";
import { PageActions } from "./PageActions";
import { PageFooter, PageState } from "./PageEnd";

type OfKind<Kind extends PageInfo["kind"]> = Extract<PageInfo, { kind: Kind }>;

const slots = { footer: PageFooter };

function TextContent({ path, url, title, description, changed }: OfKind<"text">) {
  const page = docsClient.getPage(path);
  if (!page) throw new Error(`There is no page ${path}`);
  const { toc } = use(page.load());
  const Text = page.body;
  return (
    <DocsPage toc={toc} slots={slots}>
      <DocsTitle>{title}</DocsTitle>
      <DocsDescription>{description}</DocsDescription>
      <PageActions path={path} url={url} />
      <DocsBody>
        <Text components={markdown} />
      </DocsBody>
      <PageState title={title} url={`${SITE}${siteUrl(url)}/`} changed={changed} />
    </DocsPage>
  );
}

const ApiContent = ({ title, operation }: OfKind<"api">) => (
  <DocsPage full slots={slots}>
    <DocsTitle>{title}</DocsTitle>
    <DocsBody>
      <ApiPage {...operation} />
    </DocsBody>
  </DocsPage>
);

export function DocPage(page: PageInfo) {
  return <Suspense>{page.kind === "api" ? <ApiContent {...page} /> : <TextContent {...page} />}</Suspense>;
}
