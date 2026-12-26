import { useEffect, useRef } from "react";
import { create } from "zustand";

/** One entry of the command bar, of a menu and of the list of shortcuts. */
export type Command = {
  id: string;
  title: string;
  group: string;
  run: () => void;
  shortcut?: string;
  keywords?: string[];
  /** Why it cannot run now, such as a missing scope. The command stays listed. */
  disabled?: string | undefined;
  /** Single letters act only while the canvas has the focus. */
  where?: "canvas";
};

type Registry = {
  commands: Record<string, Command>;
  open: boolean;
  add: (commands: Command[]) => void;
  remove: (ids: string[]) => void;
  setOpen: (open: boolean) => void;
};

export const useCommandRegistry = create<Registry>((set) => ({
  commands: {},
  open: false,
  add: (commands) =>
    set((state) => ({
      commands: { ...state.commands, ...Object.fromEntries(commands.map((item) => [item.id, item])) },
    })),
  remove: (ids) =>
    set((state) => ({
      commands: Object.fromEntries(Object.entries(state.commands).filter(([id]) => !ids.includes(id))),
    })),
  setOpen: (open) => set({ open }),
}));

/** Registers the commands of a page while it is mounted. Handlers may change on every render. */
export function useCommands(commands: Command[]) {
  const latest = useRef(commands);
  latest.current = commands;
  const shape = commands.map((item) => `${item.id}|${item.title}|${item.disabled ?? ""}`).join("\n");
  useEffect(() => {
    const { add, remove } = useCommandRegistry.getState();
    const stable = latest.current.map((item) => ({
      ...item,
      run: () => latest.current.find((other) => other.id === item.id)?.run(),
    }));
    add(stable);
    return () => remove(stable.map((item) => item.id));
  }, [shape]);
}

const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
const SYMBOLS: Record<string, string> = isMac
  ? { mod: "⌘", shift: "⇧", enter: "↵", escape: "Esc", delete: "⌫" }
  : { mod: "Ctrl", shift: "Shift", enter: "Enter", escape: "Esc", delete: "Del" };

/** "mod+shift+z" as the keys to show. */
export const shortcutKeys = (shortcut: string) =>
  shortcut.split("+").map((key) => SYMBOLS[key] ?? (key.length === 1 ? key.toUpperCase() : key));

function matches(event: KeyboardEvent, shortcut: string): boolean {
  const keys = shortcut.split("+");
  const key = keys.at(-1) ?? "";
  const mod = isMac ? event.metaKey : event.ctrlKey;
  if (keys.includes("mod") !== mod) return false;
  const pressed = event.key.toLowerCase();
  if (key === "?") return pressed === "?";
  if (keys.includes("shift") !== event.shiftKey) return false;
  return pressed === key || (key === "delete" && pressed === "backspace");
}

const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/** Runs the command that a key press stands for. */
export function useShortcuts() {
  useEffect(() => {
    const listen = (event: KeyboardEvent) => {
      const { commands } = useCommandRegistry.getState();
      const target = event.target;
      const onCanvas =
        target instanceof HTMLElement && (target === document.body || target.closest("[data-canvas]") !== null);
      const modal = document.querySelector("[role=dialog],[role=alertdialog],[role=menu]") !== null;
      for (const command of Object.values(commands)) {
        if (!command.shortcut || !matches(event, command.shortcut)) continue;
        const letter = !command.shortcut.startsWith("mod+");
        if (letter && (typing(target) || modal || (command.where === "canvas" && !onCanvas))) continue;
        if (!letter && modal && command.id !== "command-bar") continue;
        event.preventDefault();
        if (!command.disabled) command.run();
        return;
      }
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}
