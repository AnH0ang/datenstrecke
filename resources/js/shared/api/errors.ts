/** The one shape of every failure: a stable code, a message for a person, and what else is wrong. */
export type ApiError = {
  code: string;
  message: string;
  details?: { code: string; message: string; subject: string | null }[];
  /** Of a form: the messages by the name of the field. */
  errors?: Record<string, string[]>;
};

function shaped(error: unknown): error is ApiError {
  return typeof error === "object" && error !== null && typeof (error as ApiError).message === "string";
}

export function errorText(error: unknown): string {
  // `fetch` throws this one, and its message is about the browser.
  if (error instanceof TypeError) return "The server cannot be reached";
  if (!shaped(error)) return "The request failed";
  const [field] = Object.values(error.errors ?? {});
  return field?.[0] ?? (error.message || "The request failed");
}

export function errorCode(error: unknown): string {
  return shaped(error) ? (error.code ?? "") : "";
}

export function errorDetails(error: unknown): string[] {
  return shaped(error) ? (error.details ?? []).map((item) => item.message) : [];
}

export const isSignedOut = (error: unknown) => errorCode(error) === "unauthenticated";
export const isMissing = (error: unknown) => errorCode(error) === "not_found";
