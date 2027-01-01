import { Trans } from "@lingui/react/macro";

import type { Problem } from "../shared/connect.ts";

/** What went wrong, and what to do about it. */
export function ProblemText({ problem }: { problem: Problem }) {
  const { address, kind, detail } = problem;
  const host = URL.canParse(address) ? new URL(address).host : address;
  return (
    <>
      <p>
        {kind === "invalid" && <Trans>This is not an address. One looks like datenstrecke.example.com.</Trans>}
        {kind === "insecure" && (
          <Trans>Only a server on this computer can be opened without encryption. Use an address with https://.</Trans>
        )}
        {kind === "unreachable" && (
          <Trans>Nobody answers at {host}. Check the address and whether you are connected to its network.</Trans>
        )}
        {kind === "certificate" && (
          <Trans>This computer does not trust the certificate of {host}. Ask whoever runs the server.</Trans>
        )}
        {kind === "redirected" && (
          <Trans>{host} leads to another address. Open it in your browser, and copy the address from there.</Trans>
        )}
        {kind === "failing" && (
          <Trans>{host} answers with an error. It may still be starting, so try again in a moment.</Trans>
        )}
        {kind === "foreign" && <Trans>There is no datenstrecke at {host}.</Trans>}
      </p>
      {detail && <p className="mt-1 font-mono text-xs break-all">{detail}</p>}
    </>
  );
}
