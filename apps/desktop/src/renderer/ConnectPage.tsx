import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Field, FieldError, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Trans } from "@lingui/react/macro";
import { useEffect, useState } from "react";

import icon from "../../../studio/public/icon.svg";
import type { Connect } from "../shared/connect.ts";
import { ProblemText } from "./ProblemText.tsx";
import { ServerList } from "./ServerList.tsx";

function useConnect(): Connect | null {
  const [state, setState] = useState<Connect | null>(null);
  useEffect(() => {
    void window.connect.state().then(setState);
    return window.connect.onState(setState);
  }, []);
  return state;
}

export function ConnectPage() {
  const state = useConnect();
  const [typed, setTyped] = useState<string | null>(null);
  if (!state) return null;
  const { servers, open, opening, problem } = state;
  // What did not work stands in the field, so that the button tries it again.
  const address = typed ?? problem?.address ?? "";
  return (
    // The window has no title bar, so it is moved by its page.
    <main className="flex h-screen flex-col items-center paper gap-6 overflow-y-auto p-6 pt-14 [-webkit-app-region:drag]">
      <div className="flex items-center gap-2 text-xl font-extrabold tracking-tight">
        <img src={icon} alt="" className="size-9" /> datenstrecke
      </div>
      <Card className="w-full [-webkit-app-region:no-drag]">
        <CardHeader>
          <CardTitle className="text-xl">
            <h1>
              <Trans>Connect to a server</Trans>
            </h1>
          </CardTitle>
          <CardDescription>
            <Trans>Enter the address where you open datenstrecke in your browser.</Trans>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              window.connect.open(address);
            }}
          >
            <FieldGroup>
              <Field data-invalid={problem !== null}>
                <FieldLabel htmlFor="address">
                  <Trans>Address</Trans>
                </FieldLabel>
                <Input
                  id="address"
                  value={address}
                  onChange={(event) => setTyped(event.target.value)}
                  placeholder="datenstrecke.example.com"
                  aria-invalid={problem !== null}
                  autoFocus
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                />
                {problem && (
                  <FieldError>
                    <ProblemText problem={problem} />
                  </FieldError>
                )}
              </Field>
              <Button type="submit" disabled={opening !== null || !address.trim()}>
                {opening && <Spinner />}
                <Trans>Connect</Trans>
              </Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
      {servers.length > 0 && (
        <ServerList
          servers={servers}
          open={open}
          opening={opening}
          onOpen={(server) => {
            setTyped(null);
            window.connect.open(server);
          }}
        />
      )}
    </main>
  );
}
