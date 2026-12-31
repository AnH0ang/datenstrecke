import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FileCode2Icon, PackageIcon, PlusIcon, SearchIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { errorText, packageRemoveMutation } from "@/shared/api";
import { ActionButton, Confirm, EmptyState, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { useStored } from "@/shared/lib/storage";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { Sheet, SheetContent } from "@datenstrecke/ui/components/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { type Package, usePackages } from "../model/packages";
import { type PackageDraft, PackageForm } from "./PackageForm";
import { PackageProgress } from "./PackageProgress";

const EMPTY: PackageDraft = { known: false, engine: false, name: "", version: "", extras: "" };

export function PythonSettings() {
  const { path, project, env, branch, isMain, allowed } = useEnvironment();
  const { list, change, refresh } = usePackages();
  const [draft, setDraft] = useState<PackageDraft | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  /** The failure that somebody has read already. */
  const [read, setRead] = useStored(`package-change-read:${project}`, "");
  const remove = useMutation({
    ...packageRemoveMutation(),
    onSuccess: () => void refresh(),
    onError: (error) => toast.error(errorText(error)),
  });
  const blocked = isMain
    ? t`main is read-only. Edit on a branch`
    : (allowed("code:write") ?? (change?.active ? t`Wait until the change of the packages has ended` : undefined));
  const add = (
    <ActionButton blocked={blocked} onClick={() => setDraft(EMPTY)}>
      <PlusIcon /> <Trans>Add package</Trans>
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title={t`Python environment`}
        description={t`Every transform of the project runs in this environment, on every worker and on a laptop.`}
        actions={
          <>
            <Button variant="outline" asChild>
              <Link to="/projects/$project/files" params={{ project }} search={{ env, path: "pyproject.toml" }}>
                <FileCode2Icon /> pyproject.toml
              </Link>
            </Button>
            {add}
          </>
        }
      />
      <Loaded query={list}>
        {({ packages, locked, python }) => {
          const direct = packages.filter((item) => item.direct);
          const others = packages.filter((item) => !item.direct);
          return (
            <>
              {change && (change.active || (change.status === "failed" && change.id !== read)) && (
                <PackageProgress
                  change={change}
                  known={direct.some((item) => item.name.toLowerCase() === change.name.toLowerCase())}
                  onDismiss={() => setRead(change.id)}
                />
              )}
              {direct.length ? (
                <Card className="gap-4 overflow-hidden pt-5 pb-0">
                  <CardHeader className="px-5">
                    <CardTitle>
                      <Trans>Packages</Trans>
                    </CardTitle>
                    <CardDescription>
                      {python ? (
                        <Trans>
                          What the project asks for on <Name>{branch}</Name>, with Python <Name>{python}</Name>
                        </Trans>
                      ) : (
                        <Trans>
                          What the project asks for on <Name>{branch}</Name>
                        </Trans>
                      )}
                    </CardDescription>
                    {!locked && (
                      <CardAction>
                        <StatusBadge tone="destructive">
                          <Trans>No lockfile</Trans>
                        </StatusBadge>
                      </CardAction>
                    )}
                  </CardHeader>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>
                          <Trans>Package</Trans>
                        </TableHead>
                        <TableHead className="max-sm:hidden">
                          <Trans>Allowed</Trans>
                        </TableHead>
                        <TableHead>
                          <Trans>Locked</Trans>
                        </TableHead>
                        <TableHead className="w-24" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {direct.map((item) => (
                        <TableRow key={item.name} className="h-14">
                          <TableCell className="whitespace-normal">
                            <span className="flex flex-wrap items-center gap-1.5">
                              <span className="mr-1 font-mono text-[0.8125rem] font-bold">{item.name}</span>
                              {item.extras.map((extra) => (
                                <Badge key={extra} variant="secondary" className="font-mono font-normal">
                                  {extra}
                                </Badge>
                              ))}
                            </span>
                            {item.engine && (
                              <div className="text-xs text-muted-foreground">
                                <Trans>Runs the project</Trans>
                              </div>
                            )}
                          </TableCell>
                          <TableCell className="font-mono text-[0.8125rem] max-sm:hidden">
                            {item.version || (
                              <span className="font-sans text-sm text-muted-foreground">
                                <Trans>Any version</Trans>
                              </span>
                            )}
                          </TableCell>
                          <TableCell className="font-mono text-[0.8125rem]">
                            {item.locked || (
                              <span className="font-sans text-sm text-muted-foreground">
                                <Trans>Not locked</Trans>
                              </span>
                            )}
                          </TableCell>
                          <TableCell className="text-right max-sm:w-0 max-sm:whitespace-normal sm:space-x-1">
                            <ActionButton
                              size="sm"
                              variant="ghost"
                              blocked={blocked}
                              onClick={() =>
                                setDraft({
                                  known: true,
                                  engine: item.engine,
                                  name: item.name,
                                  version: item.version,
                                  extras: item.extras.join(", "),
                                })
                              }
                            >
                              <Trans context="verb">Change</Trans>
                            </ActionButton>
                            <ActionButton
                              size="sm"
                              variant="ghost"
                              blocked={blocked ?? (item.engine ? t`The project runs on it` : undefined)}
                              onClick={() => setRemoving(item.name)}
                            >
                              <Trans>Remove</Trans>
                            </ActionButton>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </Card>
              ) : (
                <EmptyState icon={PackageIcon} title={t`No packages yet`} action={add}>
                  <Trans>A package can be imported by every Python transform, step and notebook of the project.</Trans>
                </EmptyState>
              )}
              {others.length > 0 && <Others packages={others} />}
            </>
          );
        }}
      </Loaded>
      <Sheet open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <SheetContent className="sm:max-w-120">
          {draft && <PackageForm draft={draft} onStart={() => void refresh()} onClose={() => setDraft(null)} />}
        </SheetContent>
      </Sheet>
      <Confirm
        open={removing !== null}
        onOpenChange={() => setRemoving(null)}
        title={t`Remove ${removing ?? ""}?`}
        description={
          <Trans>
            What only this package needs goes as well. Code that imports it fails with the next build on{" "}
            <Name>{branch}</Name>.
          </Trans>
        }
        action={t`Remove`}
        destructive
        onConfirm={() => removing && remove.mutate({ path, body: { branch, name: removing } })}
      />
    </Page>
  );
}

/** What came along with the packages that the project asks for. */
function Others({ packages }: { packages: Package[] }) {
  const [search, setSearch] = useState("");
  const typed = search.trim().toLowerCase();
  const shown = packages.filter((item) => item.name.includes(typed));
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>{plural(packages.length, { one: "# more package", other: "# more packages" })}</CardTitle>
        <CardDescription>
          <Trans>What the packages above need. They change along with them.</Trans>
        </CardDescription>
        <CardAction>
          <InputGroup className="h-8 w-52 max-sm:w-36">
            <InputGroupAddon>
              <SearchIcon />
            </InputGroupAddon>
            <InputGroupInput
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t`Find a package`}
              aria-label={t`Find a package`}
            />
          </InputGroup>
        </CardAction>
      </CardHeader>
      <div className="max-h-96 overflow-auto border-t">
        <Table>
          <TableBody>
            {shown.map((item) => (
              <TableRow key={item.name}>
                <TableCell className="font-mono text-[0.8125rem] max-sm:break-all max-sm:whitespace-normal">
                  {item.name}
                </TableCell>
                <TableCell
                  className="w-full max-w-0 truncate text-xs text-muted-foreground max-sm:hidden"
                  title={item.needed_by.join(", ")}
                >
                  {item.needed_by.length > 0 && t`Needed by ${item.needed_by.join(", ")}`}
                </TableCell>
                <TableCell className="text-right font-mono text-[0.8125rem] text-muted-foreground">
                  {item.locked}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {!shown.length && (
          <p className="p-6 text-center text-sm text-muted-foreground">
            <Trans>No package matches “{search}”</Trans>
          </p>
        )}
      </div>
    </Card>
  );
}
