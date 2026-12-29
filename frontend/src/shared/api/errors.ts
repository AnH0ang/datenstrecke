import { t } from "@lingui/core/macro";

/** The one shape of every failure: a type and a list of errors with stable codes. */
export type ApiError = {
  type: string;
  errors: { code: string; detail: string; attr: string | null }[];
};

function shaped(error: unknown): error is ApiError {
  return typeof error === "object" && error !== null && Array.isArray((error as ApiError).errors);
}

export function errorText(error: unknown): string {
  if (shaped(error)) return error.errors[0]?.detail ?? t`The request failed`;
  if (error instanceof TypeError) return t`The server cannot be reached`;
  return error instanceof Error ? error.message : t`The request failed`;
}

export function errorCode(error: unknown): string {
  return shaped(error) ? (error.errors[0]?.code ?? "") : "";
}

export function errorDetails(error: unknown): string[] {
  return shaped(error) ? error.errors.slice(1).map((item) => item.detail) : [];
}

export const isSignedOut = (error: unknown) => errorCode(error) === "not_authenticated";
export const isMissing = (error: unknown) => errorCode(error) === "not_found";
