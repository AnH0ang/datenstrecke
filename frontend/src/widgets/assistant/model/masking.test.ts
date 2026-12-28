import { expect, test } from "vitest";

import { masked, wordsIn } from "./masking";

const known = wordsIn([
  "transforms: {load: {type: python, inputs: {data: customers}}}",
  'raise ValueError(f"Bad city {city}")',
  "checks: [{statistic: {name: max, column: customers, max: 0.5}}, {row_count: {min: 99}}]",
]);

test.each([
  // Polars and Python quote the values that they stumble over.
  [
    'InvalidOperationError: conversion from `str` to `i64` failed in column \'city\' for 2 out of 250 values: ["Hoang", "12a"]',
    'InvalidOperationError: conversion from `str` to `i64` failed in column \'city\' for … out of … values: ["…", "…"]',
  ],
  ["ValueError: could not convert string to float: 'Hoang'", "ValueError: could not convert string to float: '…'"],
  ["KeyError: 'Müller'", "KeyError: '…'"],
  // The words of the project's own message stay, and what it puts into them does not.
  ["ValueError: Bad city São Paulo", "ValueError: Bad city …"],
  [
    "duplicate key value: Key (email)=(a.hoang@example.com) already exists",
    "duplicate key value: Key (…) already exists",
  ],
  ["time data 2026-13-01 05:00 doesn't match a format", "time data … doesn't match a format"],
  // Parts of a number can stand in the flow by themselves, and only the whole of it is known.
  ["max of customers is 99,000, expected at most 0.5", "max of customers is …, expected at most 0.5"],
  ["checks failed: customers; pointer not moved", "checks failed: customers; pointer not moved"],
])("%s", (text, expected) => {
  expect(masked(text, known)).toBe(expected);
});
