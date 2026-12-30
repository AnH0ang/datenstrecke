/** What was done to a value, to take it back and to do it again. */
export type History<T> = {
  past: T[];
  now: T;
  future: T[];
  /** What the last change was about. Letters that are typed into one field are one change. */
  about: string;
};

const MOST = 100;

export const historyStart = <T>(now: T): History<T> => ({ past: [], now, future: [], about: "" });

/** A new state. Changes with the same `about` that follow each other are taken back together. */
export const historyPush = <T>(history: History<T>, now: T, about = ""): History<T> => ({
  past: about && about === history.about ? history.past : [...history.past, history.now].slice(-MOST),
  now,
  future: [],
  about,
});

export function historyUndo<T>(history: History<T>): History<T> {
  const before = history.past.at(-1);
  return before === undefined
    ? history
    : { past: history.past.slice(0, -1), now: before, future: [history.now, ...history.future], about: "" };
}

export function historyRedo<T>(history: History<T>): History<T> {
  const [next, ...future] = history.future;
  return next === undefined ? history : { past: [...history.past, history.now], now: next, future, about: "" };
}
