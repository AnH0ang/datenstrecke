import { expect, it } from "vitest";

import { fieldsInfer } from "./json";

it("finds the fields and their types in every value", () => {
  const texts = [
    '{"id": 1, "price": 2, "app": {"version": "4.2", "beta": false}, "tags": ["a", "b"], "gone": null}',
    '{"id": 2, "price": 2.5, "mixed": 1, "sizes": [1, 2.5]}',
    '{"mixed": "one", "odd name": 1}',
    "not json",
    "[1, 2]",
  ];
  expect(fieldsInfer(texts)).toEqual({
    id: "Int64",
    price: "Float64",
    "app.version": "String",
    "app.beta": "Boolean",
    tags: "List(String)",
    mixed: "String",
    sizes: "List(Float64)",
  });
});
