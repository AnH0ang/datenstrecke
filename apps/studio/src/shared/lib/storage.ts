import { useState } from "react";

/** View state that is kept in the browser, for this user only. */
export function useStored<T>(key: string, initial: T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => {
    const found = localStorage.getItem(key);
    if (found === null) return initial;
    try {
      return JSON.parse(found) as T;
    } catch {
      return initial;
    }
  });
  return [
    value,
    (next) => {
      localStorage.setItem(key, JSON.stringify(next));
      setValue(next);
    },
  ];
}
