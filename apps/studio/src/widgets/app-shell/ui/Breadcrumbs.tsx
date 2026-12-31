import { t } from "@lingui/core/macro";
import { Link, useLocation, useParams } from "@tanstack/react-router";
import { Fragment, useEffect } from "react";

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@datenstrecke/ui/components/breadcrumb";

import { INSTANCE, PERSONAL, PROJECT, SETTINGS } from "./navigation";

type Crumb = { title: string; to?: string; mono?: boolean };

/** Where the page sits, read from its address. */
function useCrumbs(): Crumb[] {
  const { pathname } = useLocation();
  const params = useParams({ strict: false }) as {
    project?: string;
    node?: string;
    run?: string;
    session?: string;
    report?: string;
  };
  const { project = "" } = params;
  const entries = [...PROJECT, ...SETTINGS, ...INSTANCE, ...PERSONAL].flatMap((group) => group.entries);
  if (!project) {
    const [area = "", one = ""] = pathname.split("/").filter(Boolean);
    const entry = entries.find((item) => item.to === `/${area}`);
    if (!entry) return [{ title: "datenstrecke" }];
    return one
      ? [
          { title: entry.title, to: entry.to },
          { title: one, mono: true },
        ]
      : [{ title: entry.title }];
  }
  const parts = pathname.split("/").filter(Boolean).slice(2);
  const [area = "", rest = ""] = parts;
  if (area === "") return [{ title: t`Flow` }];
  if (area === "edit")
    return [
      { title: t`Flow`, to: "/projects/$project" },
      { title: params.node ?? "", mono: true },
    ];
  if (area === "settings") {
    const entry = SETTINGS[0]?.entries.find((item) => item.to.endsWith(`/${rest}`));
    return [{ title: t`Settings`, to: "/projects/$project/settings/general" }, { title: entry?.title ?? "" }];
  }
  const entry = entries.find((item) => item.to === `/projects/$project/${area}`);
  const detail = params.node ?? params.report ?? params.run?.slice(-6) ?? (params.session ? t`Session` : undefined);
  return detail
    ? [
        { title: entry?.title ?? area, to: entry?.to ?? "" },
        { title: detail, mono: true },
      ]
    : [{ title: entry?.title ?? area }];
}

export function Breadcrumbs() {
  const crumbs = useCrumbs();
  const { project } = useParams({ strict: false }) as { project?: string };
  const title = [...crumbs.map((crumb) => crumb.title).toReversed(), project, "datenstrecke"]
    .filter(Boolean)
    .join(" · ");
  useEffect(() => {
    document.title = title;
  }, [title]);
  return (
    <Breadcrumb className={crumbs.length > 1 ? "min-w-0" : "shrink-0"}>
      <BreadcrumbList className="flex-nowrap">
        {crumbs.map((crumb, index) => (
          <Fragment key={crumb.title}>
            {index > 0 && <BreadcrumbSeparator />}
            {/* Only the last one gives way. The others would run into the arrow behind them. */}
            <BreadcrumbItem className={crumb.to ? "shrink-0" : "min-w-0"}>
              {crumb.to ? (
                <BreadcrumbLink asChild>
                  <Link to={crumb.to as "/"} params={{ project } as never}>
                    {crumb.title}
                  </Link>
                </BreadcrumbLink>
              ) : (
                <BreadcrumbPage className={crumb.mono ? "truncate font-mono text-[0.8125rem]" : "truncate font-bold"}>
                  {crumb.title}
                </BreadcrumbPage>
              )}
            </BreadcrumbItem>
          </Fragment>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  );
}
