import { Button } from "@datenstrecke/ui/components/button";
import { usePathname } from "fumadocs-core/framework";
import Link from "fumadocs-core/link";
import type { Item } from "fumadocs-core/page-tree";
import { useFooterItems } from "fumadocs-ui/utils/use-footer-items";
import { ArrowLeftIcon, ArrowRightIcon } from "lucide-react";

import { REPOSITORY } from "@/shared/config";
import { LegalLinks } from "@/shared/ui";

const day = new Intl.DateTimeFormat("en", { dateStyle: "long", timeZone: "UTC" });

/** When the page was changed, and where to say that something in it is wrong. */
export function PageState({ title, url, changed }: { title: string; url: string; changed?: string }) {
  const report = new URLSearchParams({ title: `Documentation: ${title}`, body: `On the page ${url}:\n\n` });
  return (
    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground">
      <span>{changed && `Last changed on ${day.format(new Date(changed))}`}</span>
      <Button asChild variant="ghost" size="sm">
        <a href={`${REPOSITORY}/issues/new?${report.toString()}`}>Report a problem with this page</a>
      </Button>
    </div>
  );
}

function Neighbour({ page, next = false }: { page: Item; next?: boolean }) {
  return (
    <Button asChild variant="outline" className="h-auto min-w-0 justify-start gap-4 px-4 py-3">
      <Link href={page.url}>
        {!next && <ArrowLeftIcon />}
        <span className={`min-w-0 flex-1 ${next ? "text-end" : ""}`}>
          <span className="block text-xs font-medium text-muted-foreground">{next ? "Next" : "Previous"}</span>
          <span className="block truncate">{page.name}</span>
        </span>
        {next && <ArrowRightIcon />}
      </Link>
    </Button>
  );
}

const plain = (address: string) => address.replace(/\/$/, "");

/** The pages before and after this one, in the order of the navigation. */
function Neighbours() {
  const pages = useFooterItems();
  const here = plain(usePathname());
  const index = pages.findIndex((page) => plain(page.url) === here);
  if (index < 0) return null;
  const [previous, next] = [pages[index - 1], pages[index + 1]];
  return (
    <nav aria-label="Pages before and after" className="mt-8 grid gap-5 sm:grid-cols-2">
      {previous ? <Neighbour page={previous} /> : <span />}
      {next && <Neighbour page={next} next />}
    </nav>
  );
}

/** The same below a page with text and one of the API. */
export const PageFooter = () => (
  <>
    <Neighbours />
    <LegalLinks className="mt-10 text-muted-foreground" />
  </>
);
