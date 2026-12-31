import { Card, CardDescription, CardTitle } from "@datenstrecke/ui/components/card";
import Link from "fumadocs-core/link";
import type { ReactNode } from "react";

export const LinkCards = ({ children }: { children: ReactNode }) => (
  <div className="not-prose my-6 grid gap-5 sm:grid-cols-2">{children}</div>
);

type LinkCardProps = { href: string; title: ReactNode; icon?: ReactNode; children?: ReactNode };

/** A card that leads to a page. It sinks into its shadow like a button. */
export const LinkCard = ({ href, title, icon, children }: LinkCardProps) => (
  <Link href={href} className="group rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring">
    <Card className="h-full gap-2 px-5 py-5 transition-[translate,box-shadow] group-hover:translate-(--press) group-hover:shadow-none">
      {icon && (
        <span className="mb-1 flex size-9 items-center justify-center rounded-md border on-main [&_svg]:size-4.5">
          {icon}
        </span>
      )}
      <CardTitle>{title}</CardTitle>
      <CardDescription>{children}</CardDescription>
    </Card>
  </Link>
);
