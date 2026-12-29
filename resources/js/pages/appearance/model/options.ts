import type { Appearance } from "@/shared/lib/appearance";

export type Option<Key extends keyof Appearance = keyof Appearance> = { value: Appearance[Key]; title: string };

export const MODES: Option<"mode">[] = [
  { value: "system", title: "System" },
  { value: "light", title: "Light" },
  { value: "dark", title: "Dark" },
];

export const PALETTES: Option<"palette">[] = [
  { value: "paper", title: "Paper" },
  { value: "slate", title: "Slate" },
  { value: "moss", title: "Moss" },
  { value: "rose", title: "Rose" },
  { value: "lilac", title: "Lilac" },
  { value: "contrast", title: "High contrast" },
];

/** None of them is the green, yellow or red of a state. */
export const ACCENTS: Option<"accent">[] = [
  { value: "#4da2ff", title: "Blue" },
  { value: "#2fc4b8", title: "Teal" },
  { value: "#a5d64c", title: "Lime" },
  { value: "#ff9a3d", title: "Orange" },
  { value: "#ff8ad4", title: "Pink" },
  { value: "#a898ff", title: "Violet" },
];

export const FONTS: Option<"font">[] = [
  { value: "dm-sans", title: "DM Sans" },
  { value: "inter", title: "Inter" },
  { value: "atkinson", title: "Atkinson" },
  { value: "source-serif", title: "Source Serif" },
  { value: "system", title: "System" },
];

export const CODE_FONTS: Option<"codeFont">[] = [
  { value: "geist-mono", title: "Geist Mono" },
  { value: "jetbrains-mono", title: "JetBrains Mono" },
  { value: "fira-code", title: "Fira Code" },
  { value: "system", title: "System" },
];

export const TEXT_SIZES: Option<"textSize">[] = [
  { value: "small", title: "Small" },
  { value: "default", title: "Default" },
  { value: "large", title: "Large" },
  { value: "larger", title: "Larger" },
];

export const DENSITIES: Option<"density">[] = [
  { value: "comfortable", title: "Comfortable" },
  { value: "compact", title: "Compact" },
];

export const CORNERS: Option<"corners">[] = [
  { value: "square", title: "Square" },
  { value: "soft", title: "Soft" },
  { value: "round", title: "Round" },
];

export const OUTLINES: Option<"outlines">[] = [
  { value: "bold", title: "Bold" },
  { value: "fine", title: "Fine" },
];
