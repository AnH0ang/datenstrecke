import type { Configuration } from "electron-builder";

/** Packs the app for Macs with Apple Silicon. */
export default {
  appId: "com.datenstrecke.desktop",
  productName: "datenstrecke",
  copyright: "An Hoang and contributors, Apache-2.0",
  artifactName: "${productName}-${version}-${arch}.${ext}",
  directories: { output: "dist/package" },
  files: ["dist/main", "dist/preload", "dist/renderer", "package.json"],
  npmRebuild: false,
  // The browser opens such a link when somebody has signed in there.
  protocols: { name: "datenstrecke", schemes: ["datenstrecke"] },

  mac: {
    category: "public.app-category.developer-tools",
    icon: "resources/icon.png",
    target: [{ target: "dmg", arch: "arm64" }],
    // Signed for this computer only. Others need a certificate of Apple, the hardened runtime and a notarization.
    identity: "-",
    hardenedRuntime: false,
    gatekeeperAssess: false,
  },
} satisfies Configuration;
