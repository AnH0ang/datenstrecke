import { beforeEach, expect, test } from "vitest";

import { STOPS, type Stop } from "./chapters";
import { guideHide, guideOffer, tourEnd, tourShow, useGuide } from "./store";

const stop = (chapter: string, at: number) =>
  STOPS.find((item) => item.chapter.id === chapter && item.at === at) as Stop;

beforeEach(() => useGuide.setState({ project: "", done: [], tour: null }));

test("a part is done once with its last step, however fast somebody clicks", () => {
  for (const item of STOPS.slice(0, 3)) tourShow("demo", item);
  expect(useGuide.getState()).toMatchObject({ project: "demo", done: ["flow"], tour: { chapter: "flow", step: 2 } });
  tourShow("demo", stop("flow", 2));
  expect(useGuide.getState().done).toEqual(["flow"]);
});

test("closing, hiding and offering keep what is done", () => {
  tourShow("demo", stop("runs", 0));
  tourEnd();
  expect(useGuide.getState()).toMatchObject({ project: "demo", tour: null, done: ["runs"] });
  guideHide();
  guideOffer("churn");
  expect(useGuide.getState()).toMatchObject({ project: "churn", tour: null, done: ["runs"] });
});
