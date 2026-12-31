import { t } from "@lingui/core/macro";

import { type Appearance, fontFits } from "@/shared/lib/appearance";

export type Option<Key extends keyof Appearance = keyof Appearance> = { value: Appearance[Key]; title: string };

export const MODES: Option<"mode">[] = [
  { value: "system", title: t`System` },
  { value: "light", title: t`Light` },
  { value: "dark", title: t`Dark` },
];

export const PALETTES: Option<"palette">[] = [
  { value: "paper", title: t`Paper` },
  { value: "slate", title: t`Slate` },
  { value: "moss", title: t`Moss` },
  { value: "rose", title: t`Rose` },
  { value: "lilac", title: t`Lilac` },
  { value: "contrast", title: t`High contrast` },
];

/** None of them is the green, yellow or red of a state. */
export const ACCENTS: Option<"accent">[] = [
  { value: "#4da2ff", title: t`Blue` },
  { value: "#2fc4b8", title: t`Teal` },
  { value: "#a5d64c", title: t`Lime` },
  { value: "#ff9a3d", title: t`Orange` },
  { value: "#ff8ad4", title: t`Pink` },
  { value: "#a898ff", title: t`Violet` },
];

const EVERY_FONT: Option<"font">[] = [
  { value: "dm-sans", title: "DM Sans" },
  { value: "inter", title: "Inter" },
  { value: "atkinson", title: "Atkinson" },
  { value: "source-serif", title: "Source Serif" },
  { value: "system", title: t`System` },
];
export const FONTS = EVERY_FONT.filter(({ value }) => fontFits(value));

export const CODE_FONTS: Option<"codeFont">[] = [
  { value: "geist-mono", title: "Geist Mono" },
  { value: "jetbrains-mono", title: "JetBrains Mono" },
  { value: "fira-code", title: "Fira Code" },
  { value: "system", title: t`System` },
];

export const TEXT_SIZES: Option<"textSize">[] = [
  { value: "small", title: t`Small` },
  { value: "default", title: t`Default` },
  { value: "large", title: t`Large` },
  { value: "larger", title: t`Larger` },
];

export const DENSITIES: Option<"density">[] = [
  { value: "comfortable", title: t`Comfortable` },
  { value: "compact", title: t`Compact` },
];

export const CORNERS: Option<"corners">[] = [
  { value: "square", title: t`Square` },
  { value: "soft", title: t`Soft` },
  { value: "round", title: t`Round` },
];

export const OUTLINES: Option<"outlines">[] = [
  { value: "bold", title: t`Bold` },
  { value: "fine", title: t`Fine` },
];
