import { mkdir, rename, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir, userInfo } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

import { NOTHING, type Progress, type Step } from "../shared/progress.ts";
import { portsFree } from "./ports.ts";
import { type Command, Processes, ProcessError } from "./processes.ts";
import { type Settings, settingsLoad, settingsSave } from "./settings.ts";

/** The programs that the app brings along, and the code of the server. */
export type Programs = {
  caddy: string;
  caddyfile: string;
  /** The folder with the programs of Postgres. */
  postgres: string;
  temporal: string;
  /** The folder with uv, which the workers look for on their path. */
  uv: string;
  server: string;
  /** Whether the server is a checkout, whose code changes without a new version. */
  checkout: boolean;
};

type Ports = { studio: number; api: number; postgres: number; temporal: number; temporalUi: number; mlflow: number };

const PYTHON = "3.14"; // the version in the Dockerfile
const EXTRAS = ["server", "lakes", "cloud", "ml"]; // those of the Dockerfile, and MLflow, which has an image there
/** What a shell says about the way to the network and about the person. Nothing else gets to the services. */
const PASSED = /^(HOME|USER|LOGNAME|SSL_CERT_(FILE|DIR)|(HTTPS?|ALL|NO)_PROXY)$/i;

/** The services of docker-compose.yml as processes of this computer, with all data in one folder. */
export class Stack {
  progress: Progress = NOTHING;
  private readonly processes: Processes;

  constructor(
    private readonly programs: Programs,
    private readonly data: string,
    readonly logs: string,
    private readonly onProgress: (progress: Progress) => void,
  ) {
    this.processes = new Processes(logs, join(data, "processes.json"), (error) => this.fail(error));
  }

  /** Start everything, and say where the Studio is and who signs in. Null if a service has failed. */
  async start(): Promise<{ address: string; email: string; password: string } | null> {
    this.report(NOTHING);
    try {
      await mkdir(this.data, { recursive: true });
      await this.processes.stopLeftovers();
      const settings = await settingsLoad(this.path("settings.json"), userInfo().username);
      const [api, postgres, temporal, temporalUi, mlflow] = await portsFree();
      const ports: Ports = { studio: settings.port, api, postgres, temporal, temporalUi, mlflow };
      const environment = this.environment(settings, ports);

      await Promise.all([
        this.step("packages", () => this.packagesInstall(environment)),
        this.step("database", () => this.databaseStart(environment, settings, ports)),
      ]);
      await this.step("updates", () => this.databaseUpdate(environment, settings));
      const address = `http://localhost:${ports.studio}`;
      await this.step("studio", () => this.studioStart(environment, ports, address));
      this.report({ ...this.progress, status: "running" });
      return { address, email: settings.email, password: settings.password };
    } catch (error) {
      this.fail(error instanceof ProcessError ? error : new ProcessError(String(error), ""));
      return null;
    }
  }

  async stop(): Promise<void> {
    this.report({ ...NOTHING, status: "stopping" });
    await this.processes.stop();
  }

  private path(...names: string[]): string {
    return join(this.data, ...names);
  }

  private environment(settings: Settings, ports: Ports): Record<string, string> {
    const passed = Object.entries(process.env).filter(([name, value]) => PASSED.test(name) && value !== undefined);
    return {
      ...(Object.fromEntries(passed) as Record<string, string>),
      PATH: `${this.programs.uv}:/usr/bin:/bin:/usr/sbin:/sbin`,
      LANG: "en_US.UTF-8",
      TMPDIR: tmpdir(),

      DJANGO_SECRET_KEY: settings.secretKey,
      DJANGO_DEBUG: "false",
      DATABASE_URL: `postgres://postgres:${settings.databasePassword}@127.0.0.1:${ports.postgres}/postgres`,
      TEMPORAL_ADDRESS: `127.0.0.1:${ports.temporal}`,
      MLFLOW_TRACKING_URI: `http://127.0.0.1:${ports.mlflow}/mlflow`,
      MLFLOW_DISABLE_AGENT_HINT: "1",
      MLFLOW_DISABLE_TELEMETRY: "true",
      MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "false",

      DATENSTRECKE_HOST: "localhost",
      DATENSTRECKE_STUDIO_URL: `http://localhost:${ports.studio}`,
      DATENSTRECKE_SECURE_COOKIES: "false", // plain HTTP
      DATENSTRECKE_RELEASE_CHECK: "false", // its advice is for the stack in Docker
      DATENSTRECKE_PASSWORD_SIGN_IN: "true",
      DATENSTRECKE_SIGN_UP: "false",
      DATENSTRECKE_ADMIN_EMAIL: settings.email,
      DATENSTRECKE_ADMIN_PASSWORD: settings.password,
      DATENSTRECKE_SANDBOX: "off", // the jail needs Linux
      DATENSTRECKE_WORKER_HOST: "127.0.0.1",
      DATENSTRECKE_STORE: this.path("store"),
      DATENSTRECKE_REPOS: this.path("repos"),
      DATENSTRECKE_DATA: this.path("data"),
      DATENSTRECKE_ENVIRONMENTS: this.path("environments"),

      // Python and packages of its own, because the server cleans this cache.
      UV_CACHE_DIR: this.path("uv", "cache"),
      UV_PYTHON_INSTALL_DIR: this.path("uv", "python"),
      UV_PYTHON: PYTHON,
      UV_PYTHON_PREFERENCE: "only-managed",
      PYTHONNOUSERSITE: "1",
      PYTHONUNBUFFERED: "1",
      PYTHONPYCACHEPREFIX: this.path("bytecode"), // a file inside of the app would break its signature
    };
  }

  private async packagesInstall(environment: Record<string, string>): Promise<void> {
    await this.processes.run(
      "packages",
      {
        program: join(this.programs.uv, "uv"),
        args: ["sync", "--frozen", "--no-dev", ...EXTRAS.map((name) => `--extra=${name}`)],
        folder: this.programs.server,
        environment: { ...environment, UV_PROJECT_ENVIRONMENT: this.path("python") },
      },
      (line) => this.report({ ...this.progress, detail: line.trim() }),
    );
    this.report({ ...this.progress, detail: "" });
  }

  private async databaseStart(environment: Record<string, string>, settings: Settings, ports: Ports): Promise<void> {
    const { postgres, temporal } = this.programs;
    const folder = this.path("postgres");
    const command = (program: string, args: string[]): Command => ({ program, args, folder: this.data, environment });
    if (!(await exists(folder))) {
      const password = this.path("postgres.password");
      await rm(`${folder}.new`, { recursive: true, force: true });
      await writeFile(password, settings.databasePassword, { mode: 0o600 });
      const options = {
        pgdata: `${folder}.new`,
        encoding: "UTF8",
        locale: "C",
        "locale-provider": "builtin",
        "builtin-locale": "C.UTF-8",
        username: "postgres",
        auth: "scram-sha-256",
        pwfile: password,
      };
      await this.processes.run("postgres", command(join(postgres, "initdb"), flags(options)));
      await rm(password);
      await rename(`${folder}.new`, folder);
    }
    this.processes.start({
      ...command(join(postgres, "postgres"), [
        "-D",
        folder,
        ...flags({ port: ports.postgres, listen_addresses: "127.0.0.1", unix_socket_directories: "" }),
      ]),
      name: "postgres",
      signal: "SIGINT", // waits for nobody who is connected
      base: true,
    });
    this.processes.start({
      ...command(temporal, [
        "server",
        "start-dev",
        "--ui-disable-news-fetch",
        ...flags({
          ip: "127.0.0.1",
          port: ports.temporal,
          "ui-port": ports.temporalUi,
          "ui-public-path": "/temporal",
          "db-filename": this.path("temporal.db"),
          "log-level": "warn",
        }),
      ]),
      name: "temporal",
      base: true,
    });
    const ready = command(join(postgres, "pg_isready"), [
      "--quiet",
      ...flags({ host: "127.0.0.1", port: ports.postgres }),
    ]);
    await this.until(() => this.processes.run("postgres-ready", ready).then(yes, no));
  }

  /** The tables, roles and pools. A server that has done this once need not do it at every start. */
  private async databaseUpdate(environment: Record<string, string>, settings: Settings): Promise<void> {
    const { server, checkout } = this.programs;
    const { birthtimeMs, mtimeMs } = await stat(server);
    const current = `${server} ${birthtimeMs} ${mtimeMs}`;
    if (!checkout && settings.prepared === current) return;
    await this.processes.run("migrate", this.python(environment, ["manage.py", "migrate", "--noinput"]));
    await this.processes.run("setup", this.python(environment, ["manage.py", "setup"]));
    settings.prepared = current;
    await settingsSave(this.path("settings.json"), settings);
  }

  private async studioStart(environment: Record<string, string>, ports: Ports, address: string): Promise<void> {
    this.processes.start({
      ...this.python(environment, [
        "-m",
        "mlflow",
        "server",
        "--enable-workspaces",
        ...flags({
          host: "127.0.0.1",
          port: ports.mlflow,
          workers: 1,
          "static-prefix": "/mlflow",
          "backend-store-uri": `sqlite:///${this.path("mlflow.db")}`,
          "artifacts-destination": this.path("mlartifacts"),
        }),
      ]),
      name: "mlflow",
      base: true,
    });
    this.processes.start({
      ...this.python(environment, [
        "-m",
        "granian",
        ...flags({ interface: "wsgi", host: "127.0.0.1", port: ports.api, workers: 1, "blocking-threads": 16 }),
        "config.wsgi:application",
      ]),
      name: "api",
    });
    for (const pool of ["default", "interactive"]) {
      this.processes.start({
        ...this.python(environment, ["manage.py", "worker", "--pool", pool]),
        name: `worker-${pool}`,
        signal: "SIGINT", // the only one that Python hears by itself
      });
    }
    this.processes.start({
      program: this.programs.caddy,
      args: ["run", "--adapter", "caddyfile", "--config", this.programs.caddyfile],
      folder: this.data,
      environment: {
        ...environment,
        XDG_CONFIG_HOME: this.path("caddy"),
        XDG_DATA_HOME: this.path("caddy"),
        STUDIO_PORT: String(ports.studio),
        API_PORT: String(ports.api),
        MLFLOW_PORT: String(ports.mlflow),
        TEMPORAL_UI_PORT: String(ports.temporalUi),
      },
      name: "proxy",
    });
    await this.until(() => fetch(`${address}/api/v1/session`).then((answer) => answer.ok, no));
  }

  private python(environment: Record<string, string>, args: string[]): Command {
    return { program: this.path("python", "bin", "python"), args, folder: this.programs.server, environment };
  }

  /** Ask again and again, for as long as nothing has failed. */
  private async until(ready: () => Promise<boolean>): Promise<void> {
    while (!(await ready())) {
      if (this.progress.status !== "starting") throw new ProcessError("The start was interrupted", "");
      await sleep(100);
    }
  }

  private async step(step: Step, work: () => Promise<void>): Promise<void> {
    this.report({ ...this.progress, running: [...this.progress.running, step] });
    await work();
    const { running, done } = this.progress;
    this.report({ ...this.progress, running: running.filter((other) => other !== step), done: [...done, step] });
  }

  private fail({ message, output }: ProcessError): void {
    // The first failure is the reason for those after it, and at the end of the app there is none.
    if (this.progress.status === "starting" || this.progress.status === "running") {
      this.report({ ...this.progress, status: "failed", detail: "", error: { message, output } });
    }
  }

  private report(progress: Progress): void {
    this.progress = progress;
    this.onProgress(progress);
  }
}

const flags = (options: Record<string, string | number>) =>
  Object.entries(options).map(([name, value]) => `--${name}=${value}`);

const yes = () => true;
const no = () => false;

async function exists(path: string): Promise<boolean> {
  return stat(path).then(yes, no);
}
