import { client } from "./generated/client.gen";

client.setConfig({ baseUrl: "/api/v1", credentials: "include", throwOnError: true });

function cookie(name: string): string {
  const found = document.cookie.split("; ").find((part) => part.startsWith(`${name}=`));
  return found ? decodeURIComponent(found.slice(name.length + 1)) : "";
}

client.interceptors.request.use((request) => {
  if (request.method === "POST") request.headers.set("X-CSRFToken", cookie("csrftoken"));
  return request;
});

export * from "./generated/@tanstack/react-query.gen";
export * from "./generated/sdk.gen";
export type * from "./generated/types.gen";
/** Types that several pages share. Each operation has types of its own, so these take the ones of a list. */
export type {
  BranchListBranch as Branch,
  CheckListCheck as CheckResult,
  CheckRunDiagnostic as Diagnostic,
  ConnectionListConnection as Connection,
  ConnectionListConnectionBinding as BindingView,
  InboxListItem as InboxItem,
  MemberListBinding as Binding,
  ModelGetVersion as Version,
  NodeGetColumn as Column,
  NodeListNode as NodeState,
  PlanCreateStep as PlanStep,
  PoolListPool as Pool,
  ProjectListProject as ProjectRow,
  RoleListRole as Role,
  RoleListScope as Scope,
  RunGetNode as Execution,
  TokenListToken as Token,
} from "./generated/types.gen";
export { cursorPages } from "./pages";
export { type ApiError, errorCode, errorDetails, errorText, isMissing, isSignedOut } from "./errors";
