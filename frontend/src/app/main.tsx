import { i18n } from "@lingui/core";

import "./styles.css";

// Texts also stand in constants, so the language has to be there before the modules of the app are run.
const locale = document.documentElement.lang;
const [{ messages }, reporting] = await Promise.all([
  import(`./locales/${locale}.po`),
  // The page has this element when errors go to Sentry. A blocker may refuse the file, and the Studio starts anyway.
  document.getElementById("sentry") ? import("./reporting").catch(() => undefined) : undefined,
]);
i18n.loadAndActivate({ locale, messages });
const { start } = await import("./App");
start({ onCaughtError: reporting?.onCaughtError });
