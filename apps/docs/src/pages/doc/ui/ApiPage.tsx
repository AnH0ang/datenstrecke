import { createHighlights } from "fumadocs-core/highlight/highlights";
import { Pre } from "fumadocs-ui/components/codeblock";
import { DynamicCodeBlock, type DynamicCodeblockProps } from "fumadocs-ui/components/dynamic-codeblock.core";
import { type CodeUsageGenerator, createCodeUsageGeneratorRegistry } from "fumadocs-openapi/requests/generators";
import { curl } from "fumadocs-openapi/requests/generators/curl";
import { javascript } from "fumadocs-openapi/requests/generators/javascript";
import { python } from "fumadocs-openapi/requests/generators/python";
import { createOpenAPIPage } from "fumadocs-openapi/ui";
import type { ComponentProps } from "react";

import { CodeBlock } from "@/shared/ui";

import { schemaGet } from "../api/get";

const highlighter = createHighlights();
const languages = createCodeUsageGeneratorRegistry();
/** The samples leave the token empty, which looks like a mistake. */
const withToken = (language: CodeUsageGenerator): CodeUsageGenerator => ({
  ...language,
  generate: (request, context) => language.generate(request, context)?.replace("Bearer ", "Bearer dst_..."),
});
languages.add("curl", withToken(curl));
languages.add("python", withToken(python));
languages.add("js", withToken(javascript));

const ApiCode = ({ codeblock, ...props }: Omit<DynamicCodeblockProps, "highlighter">) => (
  <DynamicCodeBlock
    {...props}
    highlighter={highlighter}
    components={{
      pre: ({ children }: ComponentProps<"pre">) => (
        <CodeBlock {...codeblock}>
          <Pre>{children}</Pre>
        </CodeBlock>
      ),
    }}
  />
);

/** An operation of the HTTP API, drawn from the schema. */
export const ApiPage = createOpenAPIPage({
  highlighter,
  codeUsages: languages,
  components: { CodeBlock: ApiCode },
  generateTypeScriptDefinitions: false,
  loadDocument: () => schemaGet(),
  // A request would go to an installation, which this site knows nothing about.
  playground: { enabled: false },
});
