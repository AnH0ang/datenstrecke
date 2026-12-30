import {
  breadcrumbsIntegration,
  browserApiErrorsIntegration,
  dedupeIntegration,
  eventFiltersIntegration,
  functionToStringIntegration,
  globalHandlersIntegration,
  httpContextIntegration,
  init,
  linkedErrorsIntegration,
  reactErrorHandler,
} from "@sentry/react";

/**
 * The errors of the Studio, for Sentry. Only loaded when the page says where they go.
 *
 * An event has the error, the browser, and the pages and requests before it. By default, the SDK also sends the address
 * of the visitor, what they clicked, and whole URLs: the query holds filters and SQL, and the end of a link from a mail
 * is a secret.
 */
const page = document.getElementById("sentry")?.textContent ?? "{}";
const { dsn, environment, release } = JSON.parse(page) as { dsn: string; environment: string; release: string };

init({
  dsn,
  environment,
  release,
  dataCollection: {
    userInfo: false,
    urlQueryParams: false,
    cookies: false,
    httpBodies: [],
    httpHeaders: { request: { allow: ["User-Agent"] }, response: false },
  },
  // Only these, so that an update of the SDK sends nothing new.
  defaultIntegrations: false,
  integrations: [
    breadcrumbsIntegration({ dom: false }),
    browserApiErrorsIntegration(),
    dedupeIntegration(),
    eventFiltersIntegration(),
    functionToStringIntegration(),
    globalHandlersIntegration(),
    httpContextIntegration(),
    linkedErrorsIntegration(),
  ],
  // What the API refuses is an object and no `Error`. The server reports its own errors.
  beforeSend: (event, hint) => (hint.originalException instanceof Error ? event : null),
});

/** For what an error page of the Studio shows. React passes all other errors on to the window. */
export const onCaughtError = reactErrorHandler((error) => console.error(error));
