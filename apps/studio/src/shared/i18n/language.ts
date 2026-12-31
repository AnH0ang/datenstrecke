import { i18n } from "@lingui/core";
import { de, enUS, es, type Locale, vi } from "date-fns/locale";

type Language = {
  name: string;
  dates: Locale;
  /** How a day and its month are written, in the patterns of date-fns. */
  day: string;
};

/** The same languages as in `LANGUAGES` of the server. */
export const LANGUAGES: Record<string, Language> = {
  en: { name: "English", dates: enUS, day: "d MMM" },
  de: { name: "Deutsch", dates: de, day: "d. MMM" },
  es: { name: "Español", dates: es, day: "d MMM" },
  vi: { name: "Tiếng Việt", dates: vi, day: "d MMM" },
};

/** The language of this page. `main.tsx` has loaded it before anything else, and another one needs a new page. */
export const language = i18n.locale;
export const { dates, day } = LANGUAGES[language] ?? { dates: enUS, day: "d MMM" };

/** Where Django looks for the language of a page and of an answer. Without it, the browser says which one it is. */
const COOKIE = "django_language";
const YEAR = 365 * 24 * 60 * 60;

/** What somebody has chosen, or nothing. */
export const languageChosen = () => new RegExp(`(?:^|; )${COOKIE}=([\\w-]+)`).exec(document.cookie)?.[1] ?? "";

export function languageChoose(chosen: string) {
  document.cookie = `${COOKIE}=${chosen}; path=/; max-age=${chosen ? YEAR : 0}; samesite=lax`;
  window.location.reload();
}
