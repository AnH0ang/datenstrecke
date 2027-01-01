import { Trans } from "@lingui/react/macro";

import type { SessionGetOutput } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";

import { BrowserButton } from "./BrowserButton";
import { ProviderIcon } from "./ProviderIcon";

type Props = { providers: SessionGetOutput["providers"]; to: string };

const csrf = () => /csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";

/** The ways to sign in without a password. They lead to the address `to` in the end. */
export const ProviderButtons = ({ providers, to }: Props) =>
  window.desktop ? (
    <BrowserButton providers={providers} onSignIn={() => window.desktop?.signIn(to)} />
  ) : (
    <div className="flex flex-col gap-3">
      {providers.map(({ id, name, url }) => (
        // The provider's flow is a page load, not a request of the Studio.
        <form key={id} method="post" action={`${url}?next=${encodeURIComponent(to)}`}>
          <input type="hidden" name="csrfmiddlewaretoken" value={csrf()} />
          <Button type="submit" variant={id === "oidc" ? "default" : "outline"} className="w-full">
            <ProviderIcon id={id} />
            <Trans>Continue with {name}</Trans>
          </Button>
        </form>
      ))}
    </div>
  );
