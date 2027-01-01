interface Window {
  /**
   * What the desktop app gives to the page, and nothing in a browser. An app can be older or newer than the server whose
   * Studio it shows, so nothing here may change its meaning or go away. Its side is `apps/desktop/src/shared/studio.ts`.
   */
  desktop?: {
    /** Whether the window has no bar at its top, so that the Studio draws it. */
    titleBar: boolean;
    /** Sign in with the browser of the computer, and come back to the address `to` of the Studio. */
    signIn: (to: string) => void;
    /** Show the window to choose another server. */
    servers: () => void;
    /** What somebody chooses in the menus of the Mac, or with a click on a notification. Ends with the function. */
    onCommand: (listener: (command: { go: string } | "find" | "sidebar") => void) => () => void;
    /** Show a notification of the Mac. A click on it leads to the address `to` of the Studio. */
    notify: (notice: { title: string; body: string; to: string }) => void;
    /** The number at the icon in the Dock. */
    waiting: (count: number) => void;
  };
}
