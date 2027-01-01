import { readFileSync, renameSync, writeFileSync } from "node:fs";

import { addressRead } from "./address.ts";

/** The servers that somebody has opened, the last one first, in a file that is a list of addresses. */
export class Servers {
  readonly #path: string;
  #list: string[];

  constructor(path: string) {
    this.#path = path;
    this.#list = read(path);
  }

  get list(): string[] {
    return this.#list;
  }

  use(server: string): void {
    this.#save([server, ...this.#list.filter((other) => other !== server)]);
  }

  remove(server: string): void {
    this.#save(this.#list.filter((other) => other !== server));
  }

  #save(list: string[]): void {
    this.#list = list;
    // In one step, so that a crash never leaves half of a file.
    writeFileSync(`${this.#path}.new`, JSON.stringify(list, null, 2));
    renameSync(`${this.#path}.new`, this.#path);
  }
}

/** Without the file, or with one that somebody has broken, the list starts again. */
function read(path: string): string[] {
  try {
    const found: unknown = JSON.parse(readFileSync(path, "utf8"));
    if (!Array.isArray(found)) return [];
    return found.flatMap((item) => {
      const address = addressRead(String(item));
      return "server" in address ? [address.server] : [];
    });
  } catch {
    return [];
  }
}
