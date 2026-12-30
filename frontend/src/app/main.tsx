import { i18n } from "@lingui/core";

import "./styles.css";

// Texts also stand in constants, so the language has to be there before the modules of the app are run.
const locale = document.documentElement.lang;
const { messages } = await import(`./locales/${locale}.po`);
i18n.loadAndActivate({ locale, messages });
await import("./App");
