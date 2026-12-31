import { CodeBlock as Frame, type CodeBlockProps, Pre } from "fumadocs-ui/components/codeblock";
import { type ComponentProps, useRef } from "react";

import { CopyButton } from "./CopyButton";

/** Code with the button that copies it. Other controls, such as a choice of languages, come with `Actions`. */
export function CodeBlock({ children, allowCopy = true, Actions, ...props }: CodeBlockProps) {
  const code = useRef<HTMLElement>(null);
  const copy = () => navigator.clipboard.writeText(code.current?.querySelector("pre")?.textContent ?? "");
  const button = allowCopy === true && <CopyButton copy={copy} label="Copy the code" />;
  return (
    <Frame
      ref={code}
      {...props}
      Actions={({ className }) =>
        Actions ? Actions({ className, children: button }) : <div className={className}>{button}</div>
      }
    >
      {children}
    </Frame>
  );
}

/** What a page has as a code block. */
export const MarkdownCode = ({ children, ...props }: ComponentProps<"pre">) => (
  <CodeBlock {...(props as CodeBlockProps)}>
    <Pre>{children}</Pre>
  </CodeBlock>
);
