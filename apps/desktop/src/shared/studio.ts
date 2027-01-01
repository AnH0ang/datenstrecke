/**
 * What the preload script gives to the Studio. Its side of it is `apps/studio/src/shared/config/desktop.d.ts`. The server
 * can be older or newer than the app, so nothing here may change its meaning or go away.
 */
export type StudioBridge = {
  signIn: (to: string) => void;
  servers: () => void;
};
