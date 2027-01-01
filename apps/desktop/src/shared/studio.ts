/** What somebody has chosen in a menu of the Mac, or by a click on a notification. `go` is an address of the Studio. */
export type Command = { go: string } | "find" | "sidebar";

export type Notice = { title: string; body: string; to: string };

/**
 * What the preload script gives to the Studio, where `apps/studio/src/shared/config/desktop.d.ts` explains it. The server
 * can be older or newer than the app, so nothing here may change its meaning or go away.
 */
export type StudioBridge = {
  titleBar: boolean;
  signIn: (to: string) => void;
  servers: () => void;
  onCommand: (listener: (command: Command) => void) => () => void;
  notify: (notice: Notice) => void;
  waiting: (count: number) => void;
};
