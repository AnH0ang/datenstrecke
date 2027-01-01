// Starts the desktop app for a test. What the app would open in the browser of this computer goes into the file `opened`
// instead, and a link in the file `link` reaches the app as if macOS had brought it. Only an installed app gets real ones.
import { app, shell } from "electron";
import { existsSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const folder = app.commandLine.getSwitchValue("user-data-dir");
const [opened, link] = [join(folder, "opened"), join(folder, "link")];

shell.openExternal = async (url) => {
  writeFileSync(`${opened}.new`, url);
  renameSync(`${opened}.new`, opened);
};
setInterval(() => {
  if (!existsSync(link)) return;
  const url = readFileSync(link, "utf8");
  rmSync(link);
  app.emit("open-url", { preventDefault() {} }, url);
}, 100);

await import("../../apps/desktop/dist/main/index.js");
