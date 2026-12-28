import { client } from "./generated/client.gen";
import type { ChartInput, Filter, MemberInput, ProjectInput, Relation } from "./generated/types.gen";

client.setConfig({ baseUrl: "/api/v1", credentials: "include", throwOnError: true });

function cookie(name: string): string {
  const found = document.cookie.split("; ").find((part) => part.startsWith(`${name}=`));
  return found ? decodeURIComponent(found.slice(name.length + 1)) : "";
}

/** What a POST needs that does not go through the client, such as the stream of an answer. */
export const csrfHeaders = () => ({ "X-CSRFToken": cookie("csrftoken") });

client.interceptors.request.use((request) => {
  if (request.method === "POST")
    for (const [name, value] of Object.entries(csrfHeaders())) request.headers.set(name, value);
  return request;
});

export * from "./generated/@tanstack/react-query.gen";
export * from "./generated/sdk.gen";
export type * from "./generated/types.gen";
export type { RoleBinding as Binding, ScopeInfo as Scope } from "./generated/types.gen";
/** What a single field can hold, for lists that need an entry for each of the values. */
export type ChartEvery = NonNullable<ChartInput["every"]>;
export type ChartKind = ChartInput["kind"];
export type ChartMeasure = NonNullable<ChartInput["measure"]>;
export type FilterOp = Filter["op"];
export type PrincipalKind = MemberInput["kind"];
export type RelationMeasure = Relation["measure"];
export type Template = NonNullable<ProjectInput["template"]>;
export { cursorPages } from "./pages";
export { type ApiError, errorCode, errorDetails, errorText, isMissing, isSignedOut } from "./errors";
