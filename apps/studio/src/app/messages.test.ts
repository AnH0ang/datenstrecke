import { toast } from "sonner";
import { expect, test } from "vitest";

import "./messages";

test("an error stays until it is closed, and the same one is there once", () => {
  toast.error("Missing scope");
  toast.error("Missing scope");
  toast.error("Missing scope", { description: "flow:run" });
  toast.success("Saved");
  expect(toast.getToasts()).toMatchObject([
    { title: "Missing scope", duration: Infinity, closeButton: true },
    { title: "Missing scope", description: "flow:run", duration: Infinity, closeButton: true },
    { title: "Saved" },
  ]);
  expect(toast.getToasts().at(-1)).not.toHaveProperty("duration");
});
