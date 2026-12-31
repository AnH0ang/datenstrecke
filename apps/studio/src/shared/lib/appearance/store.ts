import { useMemo } from "react";
import { create } from "zustand";

import { language } from "@/shared/i18n";

import { useMedia } from "../hooks";
import { readable } from "./accent";

/**
 * How the Studio looks for one person. Each value becomes an attribute of the page, such as `data-code-font`, and the
 * style sheets in `app` say what it changes. The page of the server reads `mode` and `palette` before the first paint.
 */
export type Appearance = {
  mode: "system" | "light" | "dark";
  palette: "paper" | "slate" | "moss" | "rose" | "lilac" | "contrast";
  /** Any colour, as `#rrggbb`. */
  accent: string;
  font: "dm-sans" | "inter" | "atkinson" | "source-serif" | "system";
  codeFont: "geist-mono" | "jetbrains-mono" | "fira-code" | "system";
  textSize: "small" | "default" | "large" | "larger";
  density: "comfortable" | "compact";
  corners: "square" | "soft" | "round";
  outlines: "bold" | "fine";
};

/** These two have no Vietnamese letters, and a browser would take each of them out of another font. */
const NOT_VIETNAMESE = new Set<Appearance["font"]>(["dm-sans", "atkinson"]);
export const fontFits = (font: Appearance["font"]) => language !== "vi" || !NOT_VIETNAMESE.has(font);

export const DEFAULT_APPEARANCE: Appearance = {
  mode: "system",
  palette: "paper",
  accent: "#4da2ff",
  font: fontFits("dm-sans") ? "dm-sans" : "inter",
  codeFont: "geist-mono",
  textSize: "default",
  density: "comfortable",
  corners: "soft",
  outlines: "bold",
};

const KEY = "appearance";
const DARK = "(prefers-color-scheme: dark)";

function stored(): Partial<Appearance> {
  try {
    const { font, ...others } = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Appearance>;
    return font && fontFits(font) ? { font, ...others } : others;
  } catch {
    return {};
  }
}

/** What differs from the defaults, so that whoever changed nothing gets the ones of the next release. */
const changes = (state: Appearance) =>
  Object.fromEntries(
    Object.entries(state).filter(([key, value]) => value !== DEFAULT_APPEARANCE[key as keyof Appearance]),
  );

function show(state: Appearance) {
  const page = document.documentElement;
  const dark = state.mode === "dark" || (state.mode === "system" && window.matchMedia(DARK).matches);
  page.classList.toggle("dark", dark);
  Object.assign(page.dataset, state);
  page.style.setProperty("--main", readable(state.accent));
}

// The mode had a key of its own before there was anything else to choose.
const mode = localStorage.getItem("theme");
if (mode) {
  localStorage.setItem(KEY, JSON.stringify({ mode, ...stored() }));
  localStorage.removeItem("theme");
}

export const useAppearance = create<Appearance>(() => ({ ...DEFAULT_APPEARANCE, ...stored() }));
export const setAppearance = (change: Partial<Appearance>) => useAppearance.setState(change);
export const useCustomized = () => useAppearance((state) => Object.keys(changes(state)).length > 0);

show(useAppearance.getState());
useAppearance.subscribe((state) => {
  localStorage.setItem(KEY, JSON.stringify(changes(state)));
  show(state);
});
window.matchMedia(DARK).addEventListener("change", () => show(useAppearance.getState()));
// Another tab has changed it.
window.addEventListener("storage", ({ key }) => {
  if (key === KEY) setAppearance({ ...DEFAULT_APPEARANCE, ...stored() });
});

export function useDark(): boolean {
  const chosen = useAppearance((state) => state.mode);
  const system = useMedia(DARK);
  return chosen === "dark" || (chosen === "system" && system);
}

/** The pixels of so many steps of Tailwind's spacing, for what has to calculate with the height of a row. */
export function useSpacing(steps: number): number {
  const { textSize, density } = useAppearance();
  return useMemo(() => {
    const page = getComputedStyle(document.documentElement);
    return steps * Number.parseFloat(page.getPropertyValue("--spacing")) * Number.parseFloat(page.fontSize);
    // The page has changed by the time that this runs, because the store changes it first.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [steps, textSize, density]);
}
