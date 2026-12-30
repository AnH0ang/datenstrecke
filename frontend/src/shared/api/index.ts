import { client } from "./generated/client.gen";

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
/** Types that several pages share. Each operation has types of its own, so these take the ones of a list. */
export type {
  BranchListOutputBranches as Branch,
  CatalogSearchOutputEntries as CatalogEntry,
  CheckListOutputCurrent as CheckResult,
  CheckListOutputHistory as CheckMeasure,
  CheckProposalListOutputProposals as CheckProposal,
  CheckRunOutputDiagnostics as Diagnostic,
  ConnectionListOutputConnections as Connection,
  ConnectionListOutputConnectionsBindings as BindingView,
  InboxListOutputItems as InboxItem,
  LanguageModelListOutputLanguageModels as LanguageModel,
  MemberListOutputBindings as Binding,
  ModelGetOutputVersions as Version,
  ModelStrangestListOutputRows as StrangeRow,
  ModelTrainingGetOutput as Training,
  ModelTrainingGetOutputAnomalies as Anomalies,
  ModelTrainingGetOutputClusters as Clustering,
  ModelTrainingGetOutputClustersClusters as Cluster,
  ModelTrainingGetOutputClustersTraits as Trait,
  ModelTrainingGetOutputLeaderboard as Candidate,
  ModelTrainingGetOutputTrials as Trial,
  NodeGetOutputColumns as Column,
  NodeListOutputNodes as NodeState,
  PlanCreateOutputSteps as PlanStep,
  PoolListOutputPools as Pool,
  ProjectListOutputProjects as ProjectRow,
  RequestTryOutput as Answer,
  RoleListOutputRoles as Role,
  RoleListOutputScopes as Scope,
  RunGetOutputNodes as Execution,
  SharedConnectionListOutputConnections as SharedConnection,
  TokenListOutputTokens as Token,
} from "./generated/types.gen";
export { cursorPages } from "./pages";
export { type ApiError, errorCode, errorDetails, errorText, isMissing, isSignedOut } from "./errors";
