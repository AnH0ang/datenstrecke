"use client";

import { useStaticSearch } from "fumadocs-core/search/client";
import * as Dialog from "fumadocs-ui/components/dialog/search";
import type { SharedProps } from "fumadocs-ui/contexts/search";

/** Searches in the browser, because the site has no server. */
export function SearchDialog(props: SharedProps) {
  const search = useStaticSearch();
  return (
    <Dialog.SearchDialog {...search} {...props}>
      <Dialog.SearchDialogOverlay />
      <Dialog.SearchDialogContent>
        <Dialog.SearchDialogHeader>
          <Dialog.SearchDialogIcon />
          <Dialog.SearchDialogInput />
          <Dialog.SearchDialogClose />
        </Dialog.SearchDialogHeader>
        <Dialog.SearchDialogList />
      </Dialog.SearchDialogContent>
    </Dialog.SearchDialog>
  );
}
