interface Window {
  /**
   * What the desktop app gives to the page, and nothing in a browser. An app can be older or newer than the server whose
   * Studio it shows, so nothing here may change its meaning or go away.
   */
  desktop?: {
    /** Sign in with the browser of the computer, and come back to the address `to` of the Studio. */
    signIn: (to: string) => void;
    /** Show the window to choose another server. */
    servers: () => void;
  };
}
