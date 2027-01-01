import type { Configuration } from "electron-builder";

/** Packs the app for Macs with Apple Silicon. */
export default {
  appId: "com.datenstrecke.desktop",
  productName: "datenstrecke",
  copyright: "An Hoang and contributors, Apache-2.0",
  // Without the version, so that the address of the newest release stays the same.
  artifactName: "${productName}-${os}-${arch}.${ext}",
  directories: { output: "dist/package" },
  files: ["dist/main", "dist/preload", "dist/renderer", "package.json"],
  npmRebuild: false,
  // The browser opens such a link when somebody has signed in there.
  protocols: { name: "datenstrecke", schemes: ["datenstrecke"] },

  mac: {
    category: "public.app-category.developer-tools",
    icon: "resources/icon.png",
    target: [{ target: "dmg", arch: "arm64" }],
    // Signed without a certificate of Apple, which costs money each year. Whoever downloads the app has to allow it once
    // in the settings of the Mac. With a certificate, it also needs the hardened runtime and a notarization.
    identity: "-",
    hardenedRuntime: false,
    gatekeeperAssess: false,
  },
} satisfies Configuration;
