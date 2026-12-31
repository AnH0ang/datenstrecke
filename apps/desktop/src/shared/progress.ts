/** What the start window shows, and what the main process tells it. */
export const STEPS = {
  packages: "Install the Python packages",
  database: "Start the database",
  updates: "Bring the database up to date",
  studio: "Start the Studio",
} as const;

export type Step = keyof typeof STEPS;

export type Progress = {
  status: "starting" | "running" | "stopping" | "failed";
  /** The steps. Those that go on now, and those that are done. */
  running: Step[];
  done: Step[];
  /** The last line of what takes long, such as the package that is downloaded. */
  detail: string;
  error: { message: string; output: string } | null;
};

export const NOTHING: Progress = { status: "starting", running: [], done: [], detail: "", error: null };

/** What the preload script gives to the start window. */
export type Bridge = {
  progress: () => Promise<Progress>;
  onProgress: (listener: (progress: Progress) => void) => () => void;
  retry: () => void;
  logs: () => void;
};
