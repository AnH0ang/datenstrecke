import { type ChildProcess, execFile, spawn } from "node:child_process";
import { closeSync, mkdirSync, openSync, renameSync, statSync, writeFileSync } from "node:fs";
import { open, readFile, rm } from "node:fs/promises";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as sleep } from "node:timers/promises";
import { promisify } from "node:util";

export type Command = {
  program: string;
  args: string[];
  folder: string;
  environment: Record<string, string>;
};

export type Service = Command & {
  name: string;
  /** What asks it to end in an orderly way. */
  signal?: NodeJS.Signals;
  /** Whether others need it until they have ended themselves. */
  base?: boolean;
};

type Known = { name: string; pid: number; started: string; signal: NodeJS.Signals; base: boolean };

const PATIENCE = 6000;
const LOG_SIZE = 10 * 1024 ** 2;

export class ProcessError extends Error {
  constructor(
    message: string,
    /** The end of what the process has printed. */
    readonly output: string,
  ) {
    super(message);
  }
}

/** The processes behind the Studio. Each one leads a group of its own, so that whatever it starts ends with it. */
export class Processes {
  private children = new Map<ChildProcess, Known>();
  private stopping = false;

  constructor(
    private readonly logs: string,
    /** Names what runs, for the next start of the app in case this one crashes. */
    private readonly register: string,
    private readonly onFailure: (error: ProcessError) => void,
  ) {
    mkdirSync(logs, { recursive: true });
  }

  /** Start a service, which has to run until `stop`. */
  start({ name, signal = "SIGTERM", base = false, ...command }: Service): void {
    this.refuseWhileStopping();
    const path = this.logPath(name);
    const log = openSync(path, "a");
    const child = spawn(command.program, command.args, {
      cwd: command.folder,
      env: command.environment,
      stdio: ["ignore", log, log],
      detached: true,
    });
    closeSync(log);
    this.remember(child, { name, signal, base });
    const fail = async (reason: string) => {
      this.forget(child);
      // It may have left something behind that it had started.
      if (child.pid) send(-child.pid, "SIGKILL");
      if (!this.stopping) this.onFailure(new ProcessError(`${name} ${reason}`, await tail(path)));
    };
    child.once("error", (error) => void fail(`could not start: ${error.message}`));
    child.once("exit", (code, by) => void fail(`has stopped (${by ?? `code ${code}`})`));
  }

  /** Run a command to its end. */
  async run(name: string, command: Command, onLine: (line: string) => void = () => {}): Promise<void> {
    this.refuseWhileStopping();
    const path = this.logPath(name);
    const log = await open(path, "a");
    try {
      const child = spawn(command.program, command.args, {
        cwd: command.folder,
        env: command.environment,
        stdio: ["ignore", "pipe", "pipe"],
        detached: true,
      });
      this.remember(child, { name, signal: "SIGTERM", base: false });
      for (const stream of [child.stdout, child.stderr]) {
        createInterface({ input: stream }).on("line", (line) => {
          onLine(line);
          void log.write(`${line}\n`).catch(() => {});
        });
      }
      const code = await new Promise<number | null>((resolve, reject) => {
        child.once("error", reject);
        child.once("close", resolve);
      }).finally(() => this.forget(child));
      if (code !== 0) throw new ProcessError(`${name} failed`, await tail(path));
    } finally {
      await log.close();
    }
  }

  /** Stop everything. What does not end in time is killed, with everything that it has started. */
  async stop(): Promise<void> {
    this.stopping = true;
    try {
      const all = [...this.children];
      for (const base of [false, true]) {
        const now = all.filter(([, known]) => known.base === base);
        await Promise.all(
          now.map(([child, known]) => end(known, () => child.exitCode === null && child.signalCode === null)),
        );
      }
      this.children.clear();
      await rm(this.register, { force: true });
    } finally {
      this.stopping = false;
    }
  }

  /** End what an earlier app has left behind, or its database and its ports would still be taken. */
  async stopLeftovers(): Promise<void> {
    const text = await readFile(this.register, "utf8").catch(() => "[]");
    const left = JSON.parse(text) as Known[];
    for (const base of [false, true]) {
      const now = left.filter((known) => known.base === base);
      await Promise.all(
        now.map(async (known) => {
          // The number of a process that has ended may belong to another program by now.
          const same = async () => known.started !== "" && (await startOf(known.pid)) === known.started;
          if (await same()) await end(known, same);
        }),
      );
    }
    await rm(this.register, { force: true });
  }

  private refuseWhileStopping(): void {
    if (this.stopping) throw new ProcessError("The app is stopping", "");
  }

  private remember(child: ChildProcess, about: Pick<Known, "name" | "signal" | "base">): void {
    if (child.pid === undefined) return;
    const known: Known = { ...about, pid: child.pid, started: "" };
    this.children.set(child, known);
    void startOf(child.pid).then((started) => {
      known.started = started;
      this.registerWrite();
    });
  }

  private forget(child: ChildProcess): void {
    if (this.children.delete(child)) this.registerWrite();
  }

  private registerWrite(): void {
    if (!this.stopping) writeFileSync(this.register, JSON.stringify([...this.children.values()], null, 2));
  }

  private logPath(name: string): string {
    const path = join(this.logs, `${name}.log`);
    if ((statSync(path, { throwIfNoEntry: false })?.size ?? 0) > LOG_SIZE) renameSync(path, `${path}.old`);
    return path;
  }
}

async function end(known: Known, runs: () => boolean | Promise<boolean>): Promise<void> {
  // The code of a project leads a group of its own, and would stay behind when its worker is killed.
  const below = await descendants(known.pid);
  send(-known.pid, known.signal);
  for (const until = Date.now() + PATIENCE; Date.now() < until && (await runs());) await sleep(50);
  if (!(await runs())) return;
  for (const pid of [...below, ...(await descendants(known.pid)), known.pid]) send(pid, "SIGKILL");
  while (await runs()) await sleep(50);
}

function send(pid: number, signal: NodeJS.Signals): void {
  try {
    process.kill(pid, signal);
  } catch {
    // It has ended already.
  }
}

const command = promisify(execFile);

/** When a process has started, or nothing if there is none. */
async function startOf(pid: number): Promise<string> {
  const { stdout } = await command("/bin/ps", ["-o", "lstart=", "-p", String(pid)]).catch(() => ({ stdout: "" }));
  return stdout.trim();
}

async function descendants(pid: number): Promise<number[]> {
  const { stdout } = await command("/bin/ps", ["-Ao", "pid=,ppid="]).catch(() => ({ stdout: "" }));
  const pairs = stdout
    .trim()
    .split("\n")
    .map((line) => line.trim().split(/\s+/).map(Number));
  const found = [pid];
  for (const parent of found) found.push(...pairs.flatMap(([id, above]) => (above === parent && id ? [id] : [])));
  return found.slice(1);
}

async function tail(path: string): Promise<string> {
  const text = await readFile(path, "utf8").catch(() => "");
  return text.trimEnd().split("\n").slice(-12).join("\n");
}
