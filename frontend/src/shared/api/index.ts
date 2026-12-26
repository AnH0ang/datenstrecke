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
export { cursorPages } from "./pages";
export { type ApiError, errorCode, errorDetails, errorText, isMissing, isSignedOut } from "./errors";
