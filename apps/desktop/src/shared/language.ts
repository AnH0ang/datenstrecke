import { i18n } from "@lingui/core";

/** The languages of the Studio. */
const LANGUAGES = ["en", "de", "es", "vi"];

/** Speak the first language of the computer that the app knows. Nothing may read a text before this is done. */
export async function languageLoad(wanted: readonly string[]): Promise<string> {
  const known = wanted.map((tag) => tag.slice(0, 2).toLowerCase()).find((tag) => LANGUAGES.includes(tag)) ?? "en";
  const { messages } = (await import(`../locales/${known}.po`)) as typeof import("*.po");
  i18n.loadAndActivate({ locale: known, messages });
  return known;
}
