import type { Labels } from "@datenstrecke/ui/labels";
import { t } from "@lingui/core/macro";

import { language } from "@/shared/i18n";

/** The texts that the shared components bring themselves, in the language of the page. */
export const labels: Labels = {
  locale: language,
  breadcrumb: t`breadcrumb`,
  close: t`Close`,
  commandDescription: t`Search for a command to run…`,
  commandPalette: t`Command palette`,
  loading: t`Loading`,
  more: t`More`,
  morePages: t`More pages`,
  next: t`Next`,
  nextPage: t`Go to the next page`,
  pages: t`Pages`,
  previous: t`Previous`,
  previousPage: t`Go to the previous page`,
  sidebar: t`Sidebar`,
  sidebarDescription: t`The pages of the Studio`,
  toggleSidebar: t`Toggle sidebar`,
};
