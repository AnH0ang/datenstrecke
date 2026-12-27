import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Badge } from "@datenstrecke/ui/components/badge";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { Table, TableBody, TableCell, TableRow } from "@datenstrecke/ui/components/table";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { InfoIcon, PencilIcon, SearchIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorCode, fileGetOptions } from "@/shared/api";
import { ActionButton, Code, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { count } from "@/shared/lib/format";

/** Names and versions in a uv lockfile. */
function locked(text: string): { name: string; version: string }[] {
  return [...text.matchAll(/\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"/g)].map(
    ([, name = "", version = ""]) => ({ name, version }),
  );
}

const direct = (text: string): string[] => {
  const list = /^dependencies\s*=\s*\[([\s\S]*?)\]\s*$/m.exec(text)?.[1] ?? "";
  return [...list.matchAll(/"([^"]+)"/g)].map(([, item = ""]) => item);
};

export function PythonSettings() {
  const { path, project, env, branch, isMain, allowed } = useEnvironment();
  const query = { ref: branch };
  const manifest = useQuery(fileGetOptions({ path: { ...path, path: "pyproject.toml" }, query }));
  const lock = useQuery(fileGetOptions({ path: { ...path, path: "uv.lock" }, query }));
  const [search, setSearch] = useState("");
  const packages = locked(lock.data?.content ?? "");
  const pinned = (name: string) => packages.find((item) => item.name === name)?.version;
  const shown = packages.filter((item) => item.name.includes(search.toLowerCase()));
  const edit = (
    <ActionButton
      variant="outline"
      blocked={isMain ? "main is read-only. Edit on a branch" : allowed("code:write")}
      asChild={!isMain && !allowed("code:write")}
    >
      {isMain || allowed("code:write") ? (
        <>
          <PencilIcon /> Edit pyproject.toml
        </>
      ) : (
        <Link to="/projects/$project/files" params={{ project }} search={{ env, path: "pyproject.toml" }}>
          <PencilIcon /> Edit pyproject.toml
        </Link>
      )}
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Python environment"
        description="Every transform of the project runs in this environment, on every worker and on a laptop."
        actions={edit}
      />
      <Loaded query={manifest}>
        {({ content }) => (
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>Dependencies</CardTitle>
              <CardDescription>
                What pyproject.toml asks for on <Name>{branch}</Name>
              </CardDescription>
              <CardAction>
                {lock.data ? (
                  <StatusBadge tone="success">Locked</StatusBadge>
                ) : errorCode(lock.error) === "unknown_file" ? (
                  <StatusBadge tone="destructive">No lockfile</StatusBadge>
                ) : null}
              </CardAction>
            </CardHeader>
            <CardContent className="space-y-4 px-5">
              <div className="flex flex-wrap gap-1.5">
                {direct(content).map((name) => (
                  <Badge key={name} variant="secondary" className="font-mono font-normal">
                    {name}
                  </Badge>
                ))}
              </div>
              <div className="grid grid-cols-3 gap-4 text-sm">
                {["polars", "scikit-learn", "mlflow"].map((name) => (
                  <div key={name}>
                    <div className="font-mono text-xs text-muted-foreground">{name}</div>
                    <div className="font-mono text-[13px]">{pinned(name) ?? "–"}</div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </Loaded>
      <Alert>
        <InfoIcon />
        <AlertTitle>Change a dependency on a laptop</AlertTitle>
        <AlertDescription>
          <p>
            Run <Code>uv add package</Code> in a checkout of the project, then <Code>datenstrecke push {branch}</Code>.
            That commits pyproject.toml and uv.lock together. An environment is installed from the lockfile and never
            resolved on a worker.
          </p>
        </AlertDescription>
      </Alert>
      {packages.length > 0 && (
        <Card className="gap-4 overflow-hidden pt-5 pb-0">
          <CardHeader className="px-5">
            <CardTitle>{count(packages.length)} locked packages</CardTitle>
            <CardAction>
              <InputGroup className="h-8 w-52">
                <InputGroupAddon>
                  <SearchIcon />
                </InputGroupAddon>
                <InputGroupInput
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Find a package"
                  aria-label="Find a package"
                />
              </InputGroup>
            </CardAction>
          </CardHeader>
          <div className="max-h-96 overflow-auto border-t">
            <Table>
              <TableBody>
                {shown.map((item) => (
                  <TableRow key={item.name}>
                    <TableCell className="font-mono text-[13px]">{item.name}</TableCell>
                    <TableCell className="text-right font-mono text-[13px] text-muted-foreground">
                      {item.version}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </Card>
      )}
    </Page>
  );
}
