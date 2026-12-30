import {
  CloudIcon,
  DatabaseIcon,
  FolderIcon,
  GlobeIcon,
  LayersIcon,
  type LucideIcon,
  PlugIcon,
  ServerIcon,
  SnowflakeIcon,
  WarehouseIcon,
} from "lucide-react";

type ConnectionType = { type: string; label: string; icon: LucideIcon };

const GROUPS: { title: string; types: ConnectionType[] }[] = [
  {
    title: "Files",
    types: [
      { type: "local", label: "Folder on the server", icon: FolderIcon },
      { type: "s3", label: "Amazon S3 or compatible", icon: CloudIcon },
      { type: "gcs", label: "Google Cloud Storage", icon: CloudIcon },
      { type: "azure", label: "Azure Blob Storage", icon: CloudIcon },
      { type: "webdav", label: "Nextcloud or WebDAV", icon: CloudIcon },
      { type: "sftp", label: "SFTP server", icon: ServerIcon },
    ],
  },
  {
    title: "Web",
    types: [{ type: "rest", label: "REST API or files on the web", icon: GlobeIcon }],
  },
  {
    title: "Databases",
    types: [
      { type: "mysql", label: "MySQL or MariaDB", icon: DatabaseIcon },
      { type: "sqlserver", label: "Microsoft SQL Server", icon: DatabaseIcon },
      { type: "oracle", label: "Oracle Database", icon: DatabaseIcon },
      { type: "database", label: "PostgreSQL, SQLite or another", icon: DatabaseIcon },
    ],
  },
  {
    title: "Warehouses and catalogs",
    types: [
      { type: "snowflake", label: "Snowflake", icon: SnowflakeIcon },
      { type: "bigquery", label: "Google BigQuery", icon: WarehouseIcon },
      { type: "databricks", label: "Databricks", icon: WarehouseIcon },
      { type: "iceberg", label: "Apache Iceberg catalog", icon: LayersIcon },
    ],
  },
];

/** The types that the server knows, in groups. One that a package of a project adds comes last. */
export function typeGroups(known: string[]) {
  const listed = new Set(GROUPS.flatMap(({ types }) => types.map(({ type }) => type)));
  const others = known.filter((type) => !listed.has(type)).map((type) => ({ type, label: type, icon: PlugIcon }));
  return [
    ...GROUPS.map(({ title, types }) => ({ title, types: types.filter(({ type }) => known.includes(type)) })),
    { title: "Others", types: others },
  ].filter(({ types }) => types.length > 0);
}

/** Fields that mean something only with one value of another field, such as the token of a bearer sign-in. */
const ONLY_WITH: Record<string, Record<string, { field: string; values: string[]; required?: boolean }>> = {
  rest: {
    key_name: { field: "sign_in", values: ["header", "query"], required: true },
    key: { field: "sign_in", values: ["header", "query"] },
    token: { field: "sign_in", values: ["bearer"] },
    user: { field: "sign_in", values: ["basic"], required: true },
    password: { field: "sign_in", values: ["basic"] },
    token_url: { field: "sign_in", values: ["oauth"], required: true },
    client_id: { field: "sign_in", values: ["oauth"], required: true },
    client_secret: { field: "sign_in", values: ["oauth"] },
    scope: { field: "sign_in", values: ["oauth"] },
  },
};

export type Values = Record<string, string | [string, string][]>;

/** A database can be behind an SSH server. Whatever its type is, these fields belong together. */
const isSsh = (name: string) => name.startsWith("ssh_");

/** The fields of a type in the order of the form. Hardly anybody needs an SSH server, so that comes last. */
export const fieldOrder = <T>(fields: [string, T][]) =>
  fields.toSorted(([a], [b]) => Number(isSsh(a)) - Number(isSsh(b)));

/** Whether a field counts with these values, and whether it has to be filled in then. */
export function fieldNeed(type: string, name: string, values: Values): "hidden" | "optional" | "required" {
  if (isSsh(name) && name !== "ssh_host") {
    if (!values.ssh_host) return "hidden";
    return name === "ssh_user" ? "required" : "optional";
  }
  const rule = ONLY_WITH[type]?.[name];
  if (!rule) return "optional";
  if (!rule.values.includes(String(values[rule.field] ?? ""))) return "hidden";
  return rule.required ? "required" : "optional";
}

/** What the values of a setting do, where their names do not say it. */
const VALUE_LABELS: Record<string, Record<string, string>> = {
  sign_in: {
    none: "None",
    header: "A key in a header",
    query: "A key in the address",
    bearer: "A bearer token",
    basic: "A user and a password",
    oauth: "OAuth 2.0 with client credentials",
  },
};
export const valueLabel = (name: string, value: string) => VALUE_LABELS[name]?.[value] ?? fieldLabel(value);

/** `access_key_id` as it is read: Access key ID. */
export function fieldLabel(name: string) {
  if (name === "sign_in") return "Sign-in";
  if (name === "ssh_host") return "SSH server";
  const words = name.replaceAll("_", " ").replaceAll(/\b(http|id|post|ssh|uri|url)\b/g, (word) => word.toUpperCase());
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Where a binding leads, in a few words. */
export function placeOf(config: Record<string, unknown>) {
  const text = (name: string) => (typeof config[name] === "string" ? config[name] : "");
  const server = text("host") || text("account") || text("project");
  const root = text("root").replace(/^\//, "");
  const inside = text("database") || text("service_name") || text("catalog") || (server && root);
  return (
    text("bucket") ||
    text("container") ||
    (text("url") && [text("url"), root].filter(Boolean).join("/")) ||
    text("uri") ||
    [server, inside].filter(Boolean).join("/") ||
    text("root").split("/").slice(-2).join("/")
  );
}
