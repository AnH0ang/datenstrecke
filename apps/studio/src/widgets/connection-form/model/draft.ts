import type { BindingView } from "@/shared/api";

import { fieldNeed, type Values } from "./connection-types";

type Property = {
  type?: string;
  description?: string;
  default?: string | number | boolean;
  writeOnly?: boolean;
  /** It says where the secrets go, so they are needed again after it has changed. */
  leads?: boolean;
  enum?: string[];
  format?: string;
};
/** The fields of each type of connection, from the JSON Schema of the server. */
export type Shapes = Record<string, { properties: Record<string, Property>; required?: string[] }>;
export type Kind = "prod" | "dev";
/** One binding as the form holds it. `shared` is a shared connection that stands in for settings of its own. */
export type Side = {
  bound: boolean;
  type: string;
  shared: string;
  values: Values;
  /** The values that the server has. */
  before: Values;
  /** The names of the secrets that the server has. */
  secrets: string[];
};
export type Connection = {
  name: string;
  description: string;
  prod: Side;
  dev: Side;
  /** Of a shared connection: whether every project may use it, or which ones may. */
  everywhere: boolean;
  projects: string[];
};
export type ConnectionDraft = Connection & { known: boolean };
/** A shared connection that a project may use. */
export type Lent = {
  name: string;
  description: string;
  bindings: { kind: string; type: string; config: Record<string, unknown> }[];
};

export const UNBOUND: Side = { bound: false, type: "s3", shared: "", values: {}, before: {}, secrets: [] };
export const FRESH: Connection = {
  name: "",
  description: "",
  prod: { ...UNBOUND, bound: true },
  dev: { ...UNBOUND, bound: true },
  everywhere: false,
  projects: [],
};

type View = Pick<BindingView, "kind" | "type" | "config" | "secrets"> & { shared?: string };

/** What the server knows about a binding, as the form wants it. */
export const sideOf = (bindings: View[], kind: Kind): Side => {
  const binding = bindings.find((item) => item.kind === kind);
  if (!binding) return UNBOUND;
  if (binding.shared) return { ...UNBOUND, bound: true, shared: binding.shared };
  const values = Object.fromEntries(
    Object.entries(binding.config).map(([name, value]) => [
      name,
      typeof value === "object" && value !== null
        ? Object.entries(value).map(([inner, item]): [string, string] => [inner, String(item)])
        : String(value),
    ]),
  ) as Values;
  return { bound: true, type: binding.type, shared: "", values, before: values, secrets: binding.secrets };
};

/** Whether the binding leads somewhere else than before. The server keeps no secret then. */
export const movedOf = ({ type, values, before, secrets }: Side, shapes: Shapes) =>
  secrets.length > 0 &&
  Object.entries(shapes[type]?.properties ?? {}).some(([name, { leads, default: usual = "" }]) => {
    const said = (given: Values) => {
      const value = given[name];
      return value?.length ? JSON.stringify(value) : JSON.stringify(typeof usual === "object" ? "" : String(usual));
    };
    return leads && said(values) !== said(before);
  });

/** The binding as the server wants it. What is empty, or belongs to another sign-in, stays out. */
export const bindingOf = ({ bound, type, shared, values, secrets }: Side) =>
  !bound
    ? null
    : shared
      ? { shared }
      : {
          type,
          // One of another sign-in is not needed any more, wherever the binding leads.
          ...Object.fromEntries(
            secrets.filter((name) => fieldNeed(type, name, values) === "hidden").map((name) => [name, ""]),
          ),
          ...Object.fromEntries(
            Object.entries(values)
              .filter(([name, value]) => value !== "" && fieldNeed(type, name, values) !== "hidden")
              .map(([name, value]) => [
                name,
                Array.isArray(value) ? Object.fromEntries(value.filter(([key]) => key.trim() !== "")) : value,
              ]),
          ),
        };
