const HEX = /^#[0-9a-f]{6}$/i;

/** A colour as somebody types it, with or without the hash. Null while it is not one yet. */
export function hexTyped(text: string): string | null {
  const hex = `#${text.trim().replace(/^#/, "")}`.toLowerCase();
  return HEX.test(hex) ? hex : null;
}

const channels = (hex: string) => [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
const linear = (channel: number) => {
  const part = channel / 255;
  return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
};

/** How bright a colour is, from 0 to 1, as WCAG counts it. */
export function luminance(hex: string): number {
  const [red = 0, green = 0, blue = 0] = channels(hex).map(linear);
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

/** The ink of every palette is darker than 0.006, so a text in it has a contrast of 4.5 on whatever is brighter. */
const BRIGHT_ENOUGH = 0.21;

/** Text on the accent is always dark, so a dark accent is mixed with white until that text can be read. */
export function readable(hex: string): string {
  let mixed = hex;
  for (let white = 1; luminance(mixed) < BRIGHT_ENOUGH; white += 1)
    mixed = `#${channels(hex)
      .map((channel) => Math.round(channel + ((255 - channel) * white) / 50))
      .map((channel) => channel.toString(16).padStart(2, "0"))
      .join("")}`;
  return mixed;
}
