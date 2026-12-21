/**
 * Forms and platform API errors, shaped `{ error: { code, message, details, requestId } }` by the shared
 * service error handler (services/shared/src/getaudits_shared/errors.py).
 */
export type ApiProblem = {
  /** HTTP status; 0 when the request never reached the server. */
  status: number;
  code: string;
  message: string;
  /** Request body field name to message, from a 422 `validation_error`. */
  fieldErrors: Record<string, string>;
  requestId?: string;
  /** The server's `details`, for errors a screen explains itself (tier_change, above_your_access). */
  details?: unknown;
};

export class ApiFailure extends Error {
  readonly problem: ApiProblem;
  constructor(problem: ApiProblem) {
    super(problem.message);
    this.name = "ApiFailure";
    this.problem = problem;
  }
}

type ErrorBody = {
  error?: { code?: unknown; message?: unknown; details?: unknown; requestId?: unknown };
};

type ValidationDetail = { loc?: unknown; message?: unknown };

function fieldErrorsFrom(details: unknown): Record<string, string> {
  if (!Array.isArray(details)) return {};
  const out: Record<string, string> = {};
  for (const item of details as ValidationDetail[]) {
    if (!Array.isArray(item?.loc) || typeof item.message !== "string") continue;
    const loc = item.loc.map(String);
    // Only body fields map to form controls; a bad query or path is a program error.
    if (loc[0] !== "body" || loc.length < 2) continue;
    const field = loc[1]!;
    out[field] ??= item.message;
  }
  return out;
}

const FRIENDLY: Record<number, string> = {
  401: "Your session has ended. Please sign in again.",
  403: "You do not have permission to do this.",
  404: "This record no longer exists.",
};

/** Turns an SDK error body and its response into an ApiProblem with a message fit to show. */
export function toProblem(body: unknown, response: Response | undefined): ApiProblem {
  const status = response?.status ?? 0;
  const error = (body as ErrorBody | null)?.error;
  const code = typeof error?.code === "string" ? error.code : `http_${status}`;
  const serverMessage = typeof error?.message === "string" ? error.message : "";
  const requestId = typeof error?.requestId === "string" ? error.requestId : undefined;
  const fieldErrors = code === "validation_error" ? fieldErrorsFrom(error?.details) : {};
  let message = FRIENDLY[status] ?? (status >= 500 ? "The server could not complete this request." : "");
  if (code === "out_of_scope") message = "This checklist is outside your access.";
  if (status === 409 || status === 422) message = serverMessage || "Please check the values entered.";
  if (code === "stale_draft") message = serverMessage || message;
  // Copilot's refusals for Create with AI and Convert document say what to do: AI off, allowance
  // used, too many requests, an expired upload (010 T11, FR-010-02, 04).
  if (code.startsWith("ai_") || status === 410 || status === 429) message = serverMessage || message;
  if (!message) message = serverMessage || "Something went wrong.";
  return { status, code, message, fieldErrors, requestId, details: error?.details };
}

type SdkResult<T> = { data?: T; error?: unknown; response?: Response };

/** Awaits a generated SDK call and returns its data, or throws ApiFailure. */
export async function unwrap<T>(call: Promise<SdkResult<T>>): Promise<T> {
  let result: SdkResult<T>;
  try {
    result = await call;
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  // The generated client returns a cancelled request as `{ error }`; it is a cancel, not a failure.
  if (isAbort(result.error)) throw result.error;
  if (result.response?.ok && result.error === undefined) return result.data as T;
  throw new ApiFailure(toProblem(result.error, result.response));
}

/** The ApiProblem behind an error thrown by `unwrap`, or a generic one. */
export function problemOf(err: unknown): ApiProblem {
  if (err instanceof ApiFailure) return err.problem;
  return { status: 0, code: "unknown", message: "Something went wrong.", fieldErrors: {} };
}

export function isAbort(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}
