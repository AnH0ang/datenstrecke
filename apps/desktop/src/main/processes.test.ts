import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { Processes, type ProcessError } from "./processes.ts";

let folder: string;
let failures: ProcessError[];
let processes: Processes;

const processesOpen = () => new Processes(folder, join(folder, "processes.json"), (error) => failures.push(error));
const shell = (script: string) => ({
  program: "/bin/sh",
  args: ["-c", script],
  folder,
  environment: { PATH: "/usr/bin:/bin" },
});
/** The number that a script has written, once it is there. */
const pidOf = (name: string) =>
  vi.waitFor(async () => {
    const pid = Number(await readFile(join(folder, name), "utf8"));
    expect(pid).toBeGreaterThan(0);
    return pid;
  });
const runs = (pid: number) => {
  try {
    return process.kill(pid, 0);
  } catch {
    return false;
  }
};
const registered = () =>
  vi.waitFor(async () => {
    const known = JSON.parse(await readFile(join(folder, "processes.json"), "utf8")) as { started: string }[];
    expect(known.every(({ started }) => started)).toBe(true);
    return known;
  });

beforeEach(async () => {
  folder = await mkdtemp(join(tmpdir(), "desktop "));
  failures = [];
  processes = processesOpen();
});

afterEach(async () => {
  await processes.stop();
  await rm(folder, { recursive: true, force: true });
});

test("a command hands on its lines and says at its end what went wrong", async () => {
  const lines: string[] = [];
  await processes.run("fine", shell("echo one; echo two >&2"), (line) => lines.push(line));
  expect(lines.toSorted()).toEqual(["one", "two"]);

  await expect(processes.run("bad", shell("echo the reason; exit 3"))).rejects.toMatchObject({
    message: "bad failed",
    output: "the reason",
  });
});

test("a service that ends by itself is a failure, and one that is stopped is none", async () => {
  processes.start({ ...shell("echo no room; exit 1"), name: "short" });
  await vi.waitFor(() => expect(failures).toHaveLength(1));
  expect(failures[0]).toMatchObject({ message: "short has stopped (code 1)", output: "no room" });

  processes.start({ ...shell("echo $$ > pid; exec sleep 60"), name: "long" });
  const pid = await pidOf("pid");
  await processes.stop();
  expect(runs(pid)).toBe(false);
  expect(failures).toHaveLength(1);
});

test("a service that does not listen is killed with what it has started in a group of its own", async () => {
  const child =
    "setpgrp(0, 0); $SIG{INT} = $SIG{TERM} = 'IGNORE'; open(F, '>', 'child'); print F $$; close F; sleep 60";
  processes.start({ ...shell(`trap '' INT TERM; perl -e "${child.replaceAll("$", "\\$")}"; sleep 60`), name: "deaf" });
  const pid = await pidOf("child");
  await processes.stop();
  expect(runs(pid)).toBe(false);
}, 15_000);

test("the next app ends what a crashed one has left behind", async () => {
  processes.start({ ...shell("echo $$ > pid; exec sleep 60"), name: "left" });
  const pid = await pidOf("pid");
  await registered();

  await processesOpen().stopLeftovers();

  await vi.waitFor(() => expect(runs(pid)).toBe(false));
});

test("a process that has got the number of an old one is left alone", async () => {
  processes.start({ ...shell("echo $$ > pid; exec sleep 60"), name: "other" });
  const pid = await pidOf("pid");
  const [known] = await registered();
  const register = join(folder, "old.json");
  const { writeFile } = await import("node:fs/promises");
  await writeFile(register, JSON.stringify([{ ...known, started: "Thu Jan  1 00:00:00 1970" }]));

  await new Processes(folder, register, () => {}).stopLeftovers();

  expect(runs(pid)).toBe(true);
});
