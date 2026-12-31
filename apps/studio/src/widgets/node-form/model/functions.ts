/** The functions of Polars SQL that the expression editor completes and explains. A test of the engine runs every example. */
import groups from "./functions.json";

export type SqlFunction = {
  name: string;
  /** What it writes, with the place of the cursor as `|`. */
  insert: string;
  hint: string;
  example: string;
  result: string;
};
export type FunctionGroup = { title: string; about?: string; functions: SqlFunction[] };

export const FUNCTION_GROUPS: FunctionGroup[] = groups;
export const FUNCTIONS = FUNCTION_GROUPS.flatMap((group) => group.functions);
