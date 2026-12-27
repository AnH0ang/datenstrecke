import { useSyncExternalStore } from "react";

export type Theme = "system" | "light" | "dark";

const media = window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();

const stored = (): Theme => (localStorage.getItem("theme") as Theme | null) ?? "system";
const dark = () => stored() === "dark" || (stored() === "system" && media.matches);

function apply() {
  document.documentElement.classList.toggle("dark", dark());
  for (const listener of listeners) listener();
}

media.addEventListener("change", apply);

export function setTheme(theme: Theme) {
  localStorage.setItem("theme", theme);
  apply();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const useTheme = () => ({
  theme: useSyncExternalStore(subscribe, stored),
  dark: useSyncExternalStore(subscribe, dark),
});
