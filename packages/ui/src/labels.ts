import { createContext, use } from "react";

/** The texts that the components bring themselves, most of them for screen readers. */
const ENGLISH = {
  /** How numbers are written. */
  locale: "en",
  breadcrumb: "breadcrumb",
  close: "Close",
  commandDescription: "Search for a command to run…",
  commandPalette: "Command palette",
  loading: "Loading",
  more: "More",
  morePages: "More pages",
  next: "Next",
  nextPage: "Go to the next page",
  pages: "Pages",
  previous: "Previous",
  previousPage: "Go to the previous page",
  sidebar: "Sidebar",
  sidebarDescription: "The pages of the app",
  toggleSidebar: "Toggle sidebar",
};

export type Labels = typeof ENGLISH;

/** An app in another language puts its own texts around its pages. */
export const LabelsContext = createContext<Labels>(ENGLISH);

export const useLabels = () => use(LabelsContext);
