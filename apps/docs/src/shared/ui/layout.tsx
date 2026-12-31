import type { BaseLayoutProps } from "fumadocs-ui/layouts/shared";

import { REPOSITORY, siteUrl } from "@/shared/config";

/** The header, which is the same on every page. */
export const layout: BaseLayoutProps = {
  nav: {
    title: (
      <>
        <img src={siteUrl("/logo.svg")} alt="" className="size-7" />
        datenstrecke
      </>
    ),
  },
  githubUrl: REPOSITORY,
};
