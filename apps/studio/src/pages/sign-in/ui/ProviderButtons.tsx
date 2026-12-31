import { Trans } from "@lingui/react/macro";

import type { SessionGetOutput } from "@/shared/api";
import { Button } from "@datenstrecke/ui/components/button";

import { ProviderIcon } from "./ProviderIcon";

const csrf = () => /csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";

/** One button for each provider. They lead to the address `to` in the end. */
export const ProviderButtons = ({ providers, to }: { providers: SessionGetOutput["providers"]; to: string }) => (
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
