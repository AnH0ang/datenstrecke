import { Trans } from "@lingui/react/macro";
import type { ReactNode } from "react";

import { useSession } from "@/entities/session";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

type Props = { title: string; description?: ReactNode; children: ReactNode };

const LINK = "underline-offset-4 hover:underline";

/** Nobody has to sign in to read them. */
function LegalLinks() {
  const { data: session } = useSession();
  if (!session?.imprint && !session?.privacy_policy) return null;
  return (
    <nav className="flex gap-6 text-sm text-muted-foreground">
      {session.imprint && (
        <a href={session.imprint} target="_blank" rel="noreferrer" className={LINK}>
          <Trans>Imprint</Trans>
        </a>
      )}
      {session.privacy_policy && (
        <a href={session.privacy_policy} target="_blank" rel="noreferrer" className={LINK}>
          <Trans>Privacy policy</Trans>
        </a>
      )}
    </nav>
  );
}

/** The frame of every page that somebody can open without a session. */
export const Entrance = ({ title, description, children }: Props) => (
  <main className="flex min-h-svh flex-col items-center justify-center paper gap-6 bg-background p-6">
    <div className="flex items-center gap-2 text-xl font-extrabold tracking-tight">
      <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" className="size-9" /> datenstrecke
    </div>
    <Card className="w-full max-w-sm">
      <CardHeader>
        <CardTitle className="text-xl">
          <h1>{title}</h1>
        </CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
    <LegalLinks />
  </main>
);
