import { randomBytes } from "node:crypto";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

import { portFree } from "./ports.ts";

/** What has to be the same at every start. */
export type Settings = {
  /** Encrypts the secrets of connections. Without it, nobody can read them again. */
  secretKey: string;
  databasePassword: string;
  /** The one account of this installation. The app signs in with it, and nobody has to know the password. */
  email: string;
  password: string;
  /** The Studio keeps its appearance and the like in the browser, and there they belong to the port. */
  port: number;
  /** Which server has brought the database up to date last. */
  prepared: string;
};

const secret = () => randomBytes(24).toString("hex");

export async function settingsLoad(path: string, user: string): Promise<Settings> {
  const text = await readFile(path, "utf8").catch((error: NodeJS.ErrnoException) => {
    // Any other problem must not end in new secrets, which would lock the old data away.
    if (error.code === "ENOENT") return "{}";
    throw error;
  });
  const known = JSON.parse(text) as Partial<Settings>;
  const settings: Settings = {
    secretKey: known.secretKey ?? secret(),
    databasePassword: known.databasePassword ?? secret(),
    email: known.email ?? `${user.toLowerCase().replaceAll(/[^a-z0-9.-]/g, "-")}@localhost`,
    password: known.password ?? secret(),
    port: await portFree(known.port),
    prepared: known.prepared ?? "",
  };
  await settingsSave(path, settings);
  return settings;
}

export async function settingsSave(path: string, settings: Settings): Promise<void> {
  await mkdir(dirname(path), { recursive: true });
  // In one step, so that a crash never leaves half of a file. Only the owner may read the secrets.
  await writeFile(`${path}.new`, JSON.stringify(settings, null, 2), { mode: 0o600 });
  await rename(`${path}.new`, path);
}
