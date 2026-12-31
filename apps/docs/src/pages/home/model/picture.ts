/** The addresses of a screenshot in both modes. */
export type Picture = { light: string; dark: string };

/** The part of a screenshot that is shown: where it begins, and how wide it is, as shares of the whole picture. */
export type Crop = { left: number; top: number; width: number };

/** A page of the Studio without its sidebar. */
export const PAGE: Crop = { left: 0.191, top: 0, width: 0.809 };
