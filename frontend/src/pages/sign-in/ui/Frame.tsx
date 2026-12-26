import type { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";

/** What signing in and signing up look like around their forms. */
export const Frame = ({ title, children }: { title: string; children: ReactNode }) => (
  <main className="flex min-h-svh flex-col items-center justify-center paper gap-6 bg-background p-6">
    <div className="flex items-center gap-2 text-xl font-extrabold tracking-tight">
      <img src="/icon.svg" alt="" className="size-9" /> datenstrecke
    </div>
    <Card className="w-full max-w-sm">
      <CardHeader>
        <CardTitle className="text-xl">{title}</CardTitle>
        <CardDescription>Build, run and ship data flows and models.</CardDescription>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  </main>
);
