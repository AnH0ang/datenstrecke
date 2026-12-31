import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { secondFactorBeginMutation, secondFactorGetOptions } from "@/shared/api";
import { Ago, Loading } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Dialog, DialogContent } from "@datenstrecke/ui/components/dialog";

import { SecondFactorRemoval } from "./SecondFactorRemoval";
import { SecondFactorSetup } from "./SecondFactorSetup";

export function SecondFactorCard() {
  const client = useQueryClient();
  const { data } = useQuery(secondFactorGetOptions());
  const [open, setOpen] = useState<"setup" | "removal" | null>(null);
  // Each one replaces the key from before, so it is asked for by a click and not when something is drawn.
  const begin = useMutation(secondFactorBeginMutation());
  const setUp = () => {
    begin.mutate({});
    setOpen("setup");
  };
  const close = () => {
    setOpen(null);
    void client.invalidateQueries({ queryKey: secondFactorGetOptions().queryKey });
  };
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Second factor</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            The sign-in then also asks for a code of an authenticator app on your phone. Your tokens go on working
            without one.
          </Trans>
        </CardDescription>
        <CardAction>
          {data && (
            <Button size="sm" variant="outline" onClick={() => (data.since ? setOpen("removal") : setUp())}>
              {data.since ? t`Turn off` : t`Set up`}
            </Button>
          )}
        </CardAction>
      </CardHeader>
      {data?.since && (
        <CardContent className="px-5 text-sm">
          <Trans>
            On since <Ago at={data.since} />.
          </Trans>{" "}
          {t`${data.recovery_codes} of 10 recovery codes are left.`}
          {data.recovery_codes < 3 && ` ${t`For new ones, turn it off and set it up again.`}`}
        </CardContent>
      )}
      <Dialog open={open !== null} onOpenChange={(next) => !next && close()}>
        <DialogContent className="max-h-[calc(100svh-2rem)] overflow-auto">
          {open === "setup" && <SecondFactorSetup begun={begin} onClose={close} />}
          {open === "removal" && <SecondFactorRemoval onClose={close} />}
          {open === null && <Loading rows={3} />}
        </DialogContent>
      </Dialog>
    </Card>
  );
}
