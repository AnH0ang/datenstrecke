import "./styles.css";

import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import type { ConnectBridge } from "../shared/connect.ts";
import { languageLoad } from "../shared/language.ts";
import { ConnectPage } from "./ConnectPage.tsx";

declare global {
  interface Window {
    connect: ConnectBridge;
  }
}

const dark = matchMedia("(prefers-color-scheme: dark)");
const themeSet = () => document.documentElement.classList.toggle("dark", dark.matches);
dark.addEventListener("change", themeSet);
themeSet();

document.documentElement.lang = await languageLoad(navigator.languages);
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nProvider i18n={i18n}>
      <ConnectPage />
    </I18nProvider>
  </StrictMode>,
);
