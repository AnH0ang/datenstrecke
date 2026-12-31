import { type AddressInfo, createServer } from "node:net";

/** A port of this computer that nobody uses: the wanted one if it is free, or any other one. */
export async function portFree(wanted = 0): Promise<number> {
  const [port] = await portsOpen([wanted]).catch(() => portsOpen([0]));
  return port!;
}

/** Five different ports that are free. They are all held until the last one is found. */
export async function portsFree(): Promise<[number, number, number, number, number]> {
  return (await portsOpen([0, 0, 0, 0, 0])) as [number, number, number, number, number];
}

async function portsOpen(wanted: number[]): Promise<number[]> {
  const servers = wanted.map(() => createServer());
  try {
    return await Promise.all(
      servers.map(
        (server, index) =>
          new Promise<number>((resolve, reject) => {
            server.once("error", reject);
            server.listen(wanted[index], "127.0.0.1", () => resolve((server.address() as AddressInfo).port));
          }),
      ),
    );
  } finally {
    await Promise.all(servers.map((server) => new Promise((resolve) => server.close(resolve))));
  }
}
