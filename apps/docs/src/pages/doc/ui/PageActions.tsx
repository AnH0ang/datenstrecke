import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { ChevronDownIcon, FileTextIcon, MessageCircleIcon, PencilIcon } from "lucide-react";

import { REPOSITORY, SITE, siteUrl } from "@/shared/config";
import { CopyButton } from "@/shared/ui";

/** What somebody can do with the text of a page. The file with its Markdown stands next to it. */
export function PageActions({ path, url }: { path: string; url: string }) {
  const file = siteUrl(`${url}.md`);
  const question = encodeURIComponent(`Read ${SITE}${file}, I want to ask questions about it.`);
  // The browser wants to see the text promised right after the click, and not once it has loaded.
  const copy = () =>
    navigator.clipboard.write([new ClipboardItem({ "text/plain": fetch(file).then((response) => response.text()) })]);
  return (
    <div className="-mt-2 flex flex-wrap items-center gap-3 border-b pb-6">
      <CopyButton copy={copy} label="Copy the page as Markdown">
        Copy as Markdown
      </CopyButton>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm">
            Open
            <ChevronDownIcon />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem asChild>
            <a href={file}>
              <FileTextIcon />
              The Markdown
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <a href={`${REPOSITORY}/edit/main/apps/docs/content/docs/${encodeURI(path)}`}>
              <PencilIcon />
              Edit on GitHub
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <a href={`https://claude.ai/new?q=${question}`}>
              <MessageCircleIcon />
              Ask Claude
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <a href={`https://chatgpt.com/?q=${question}`}>
              <MessageCircleIcon />
              Ask ChatGPT
            </a>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
