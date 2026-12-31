import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { createElement, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";

function rendered<T>(element: ReactNode, read: (holder: HTMLElement) => T): T {
  const holder = document.createElement("div");
  const root = createRoot(holder);
  flushSync(() => root.render(createElement(I18nProvider, { i18n }, element)));
  const result = read(holder);
  // Not at once: React may still be at work on the page that asked for it.
  setTimeout(() => root.unmount());
  return result;
}

/** An element as HTML, for a file that somebody saves. Whatever it shows is escaped as on a page. */
export const htmlOf = (element: ReactNode): string => rendered(element, (holder) => holder.innerHTML);

/** The same as XML, which a file with only a picture has to be. */
export const xmlOf = (element: ReactNode): string =>
  rendered(element, (holder) => (holder.firstChild ? new XMLSerializer().serializeToString(holder.firstChild) : ""));
