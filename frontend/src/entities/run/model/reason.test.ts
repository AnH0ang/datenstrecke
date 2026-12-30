import { i18n } from "@lingui/core";
import { expect, test } from "vitest";

import { messages } from "@/app/locales/de.po";

test("a reason of the engine is said in the language of the page, one after the other", async () => {
  i18n.loadAndActivate({ locale: "de", messages });
  // The texts stand in constants, so the module has to come after the language.
  const { reasonText } = await import("./reason");
  const said = (reason: string) => reasonText(reason);
  expect(said("definition changed; upstream rebuilt: orders, shops")).toBe(
    "Definition geändert; vorgelagert neu gebaut: orders, shops",
  );
  expect(said("2 checks to run; waits for an approval")).toBe("2 Prüfungen stehen aus; wartet auf eine Freigabe");
  expect(said("min_age changed to 18")).toBe("min_age geändert auf 18");
  // One that a newer engine gives stays readable.
  expect(said("the moon is full")).toBe("the moon is full");
});
