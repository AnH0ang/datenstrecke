import schema from "@datenstrecke/api-client/openapi.yaml?raw";
import { createOpenAPI } from "fumadocs-openapi/server";
import { parse } from "yaml";

import { INSTALLATION } from "@/shared/config";

/** The groups in the order of the navigation. The schema names them after the apps of the server. */
export const GROUPS = {
  projects: "Projects, branches and files",
  flows: "Flows",
  runs: "Runs, nodes and triggers",
  explorations: "Explore data",
  catalog: "Catalog",
  registry: "Models",
  reports: "Reports",
  connections: "Connections and channels",
  notebooks: "Notebooks",
  packages: "Python packages",
  assistant: "Assistant",
  access: "Members, roles and audit log",
  authentication: "Tokens and service accounts",
};

/** What only the Studio and the proxy of an installation call: signing in, and who may open MLflow. */
const INTERNAL = /^(account|demo|gate|invitation|password|second_factor|session|sign_up|usage)_/;

type Operation = { operationId: string; summary?: string; security?: Record<string, unknown>[] };
type Schema = { servers: unknown; tags: unknown; paths: Record<string, Record<string, Operation>> };

const sentence = (id: string) => id.charAt(0).toUpperCase() + id.slice(1).replaceAll("_", " ");

/** The schema of the server, for somebody who calls the API from outside. */
function outside() {
  const { paths, ...rest } = parse(schema) as Schema;
  const kept = Object.entries(paths).flatMap(([path, methods]) => {
    const operations = Object.entries(methods)
      .filter(([, { operationId }]) => !INTERNAL.test(operationId))
      .map(([method, operation]) => [
        method,
        {
          ...operation,
          summary: sentence(operation.operationId),
          // The other way is the cookie of the Studio.
          security: operation.security?.filter((way) => "token" in way),
        },
      ]);
    return operations.length ? [[path, Object.fromEntries(operations)]] : [];
  });
  return {
    ...rest,
    servers: [{ url: `${INSTALLATION}/api/v1` }],
    tags: Object.entries(GROUPS).map(([name, title]) => ({ name, "x-displayName": title })),
    paths: Object.fromEntries(kept),
  };
}

export const openapi = createOpenAPI({
  input: { datenstrecke: () => outside() as never },
  // The browser gets it once, as a file, and not with each page.
  includeDocument: false,
});

/** The bundled schema, which the pages of the API are drawn from. */
export const openapiDocument = async () => (await openapi.getSchema("datenstrecke")).bundled;
