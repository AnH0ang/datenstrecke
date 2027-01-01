import { nativeTheme } from "electron";

/** The colors of a page before it is there, so that nothing flashes: `--background` in light and dark. */
export const background = () => (nativeTheme.shouldUseDarkColors ? "#1b2a37" : "#f3eee3");
