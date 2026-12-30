import { language } from "@/shared/i18n";

/** The menus and the search of Monaco in the language of the page. It reads them once, while it loads. */
export const monacoTexts = async () => {
  if (language === "de") await import("monaco-editor/nls/lang/de");
};
