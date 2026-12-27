import {
  CloudIcon,
  DatabaseIcon,
  FolderIcon,
  LayersIcon,
  type LucideIcon,
  PlugIcon,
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
    ],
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

/** `access_key_id` as it is read: Access key ID. */
export function fieldLabel(name: string) {
  const words = name.replaceAll("_", " ").replaceAll(/\b(http|id|uri|url)\b/g, (word) => word.toUpperCase());
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Where a binding leads, in a few words. */
export function placeOf(config: Record<string, unknown>) {
  const text = (name: string) => (typeof config[name] === "string" ? config[name] : "");
  const server = text("host") || text("account") || text("project");
  const inside = text("database") || text("service_name") || text("catalog");
  return (
    text("bucket") ||
    text("container") ||
    text("url") ||
    text("uri") ||
    [server, inside].filter(Boolean).join("/") ||
    text("root").split("/").slice(-2).join("/")
  );
}
