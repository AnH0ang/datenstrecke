import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";

import { Page } from "./Page";
import "./styles.css";

const root = document.getElementById("root");
const page = (
  <StrictMode>
    <Page />
  </StrictMode>
);

if (root) {
  // A build has the page as HTML already, and the development server doesn't.
  if (import.meta.env.DEV) createRoot(root).render(page);
  else hydrateRoot(root, page);
}
