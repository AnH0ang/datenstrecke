import type { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

type Props = { title: string; description?: ReactNode; children: ReactNode };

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
  </main>
);
