import "./styles.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import type { Bridge } from "../shared/progress.ts";
import { StartPage } from "./StartPage.tsx";

declare global {
  interface Window {
    desktop: Bridge;
  }
}

const dark = matchMedia("(prefers-color-scheme: dark)");
const themeSet = () => document.documentElement.classList.toggle("dark", dark.matches);
dark.addEventListener("change", themeSet);
themeSet();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StartPage />
  </StrictMode>,
);
