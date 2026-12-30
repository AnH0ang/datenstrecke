import { expect, test } from "vitest";

import { historyPush, historyRedo, historyStart, historyUndo } from "./history";

test("a change is taken back and done again", () => {
  const changed = historyPush(historyPush(historyStart("a"), "b"), "c");
  expect(historyUndo(changed).now).toBe("b");
  expect(historyUndo(historyUndo(changed)).now).toBe("a");
  expect(historyRedo(historyUndo(changed))).toMatchObject({ past: ["a", "b"], now: "c", future: [] });
  // A new change after going back leaves nothing to do again.
  expect(historyPush(historyUndo(changed), "d")).toMatchObject({ past: ["a", "b"], now: "d", future: [] });
  expect(historyUndo(historyStart("a")).now).toBe("a");
  expect(historyRedo(historyStart("a")).now).toBe("a");
});

test("letters typed into one field are one change", () => {
  const typed = ["S", "Sa", "Sal"].reduce((history, text) => historyPush(history, text, "title"), historyStart(""));
  expect(typed.past).toEqual([""]);
  // Typing again after undo is a change of its own.
  expect(historyPush(historyUndo(typed), "X", "title").past).toEqual([""]);
  expect(historyPush(typed, "Sales", "description").past).toEqual(["", "Sal"]);
});
