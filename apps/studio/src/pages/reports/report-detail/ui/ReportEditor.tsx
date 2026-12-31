import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import {
  ChartColumnIcon,
  HashIcon,
  ListFilterIcon,
  type LucideIcon,
  PlusIcon,
  PresentationIcon,
  Redo2Icon,
  SaveIcon,
  Table2Icon,
  TypeIcon,
  Undo2Icon,
} from "lucide-react";
import { useState } from "react";

import { branchKey, useEnvironment } from "@/entities/environment";
import type { Report, ReportItem } from "@/entities/report";
import { useFileSave } from "@/features/file-save";
import { Confirm, EmptyState, IconButton, Page, Problem, UnsavedGuard } from "@/shared/kit";
import { shortcutKeys, useCommands } from "@/shared/lib/commands";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { HeaderActions } from "@/widgets/app-shell";

import { draftWrite, itemsOf, type Tile } from "../model/draft";
import { useDraft } from "../model/use-draft";
import { useDraftNumbers, useKnownNumbers } from "../model/use-draft-numbers";
import type { Answer } from "../model/use-report";
import { useTileClipboard } from "../model/use-tile-clipboard";
import { FilterEditor } from "./FilterEditor";
import { ItemDialog } from "./ItemDialog";
import { ReportCanvas } from "./ReportCanvas";
import { ReportItemCard, titleOf } from "./ReportItemCard";
import { ReportSettings } from "./ReportSettings";

type Props = {
  report: Report;
  /** The file as it was when the editing began. The server refuses to save over a newer one. */
  file: { path: string; content: string; hash: string };
  /** The numbers of what is saved, and the last rows of a table that changed. */
  answerOf: (item: ReportItem) => Answer | undefined;
  oldOf: (item: ReportItem) => Answer | undefined;
  /** Whether the numbers of what is saved are still on their way. */
  loading: boolean;
  onClose: () => void;
};

const KINDS: { label: string; icon: LucideIcon; item: ReportItem }[] = [
  { label: t`Chart`, icon: ChartColumnIcon, item: { type: "chart" } },
  { label: t`Key figure`, icon: HashIcon, item: { type: "chart", kind: "figure", width: "quarter" } },
  { label: t`Table`, icon: Table2Icon, item: { type: "table", rows: 10 } },
  { label: t`Text`, icon: TypeIcon, item: { type: "text", text: "" } },
];

/** A report while it is edited: the page itself. Its tools stand in the bar at the top, and on each tile. */
export function ReportEditor(props: Props) {
  // What the page fetches in the meantime must not change what is edited.
  const [{ report, file }] = useState(props);
  const { answerOf: savedOf, oldOf, loading, onClose } = props;
  const { knownOf } = useKnownNumbers();
  const hidden = useEnvironment().allowed("dataset:preview") !== undefined;
  const rowsOf = (item: ReportItem) => (savedOf(item) ?? knownOf(item) ?? oldOf(item))?.table?.rows.length;
  const { draft, changed, ...edit } = useDraft(report, rowsOf);
  const { answerOf, error, pending } = useDraftNumbers(itemsOf(draft), savedOf, loading);
  const [selected, setSelected] = useState<string | null>(null);
  const [opened, setOpened] = useState<{ id?: string; item: ReportItem } | null>(null);
  const [filter, setFilter] = useState<number | null>(null);
  const [leaving, setLeaving] = useState(false);
  const save = useFileSave();

  const chosen = draft.tiles.find(({ id }) => id === selected);
  const nameOf = ({ item }: Tile) => titleOf(item, answerOf(item)) || "text";
  /** A tile that was added is chosen, and comes into view. */
  const show = (id: string) => {
    setSelected(id);
    requestAnimationFrame(() =>
      document.querySelector(`[data-tile="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
    );
  };
  const add = (item: ReportItem, after?: string) => show(edit.add(item, after));
  const remove = (id: string) => {
    edit.remove(id);
    setSelected(null);
  };
  const begin = (item: ReportItem) => (item.type === "text" ? add(item) : setOpened({ item }));
  const clipboard = useTileClipboard(chosen?.item, (items) =>
    // A place on another page says nothing here, but the size does.
    items.forEach((item) => add(item, selected ?? undefined)),
  );

  const titled = draft.title.trim() !== "";
  const store = () => {
    if (!changed) return onClose();
    save.mutate(
      {
        message: `Edit the report ${draft.title.trim()}`,
        files: [{ path: file.path, content: draftWrite(file.content, draft, report), base_hash: file.hash }],
      },
      { onSuccess: onClose },
    );
  };
  const filterAdd = () => {
    edit.set({ filters: [...draft.filters, { column: "" }] });
    setFilter(draft.filters.length);
  };

  const group = t`Report`;
  const none = chosen ? undefined : t`Choose a tile first`;
  useCommands([
    {
      id: "report:save",
      title: t`Save the report`,
      group,
      shortcut: "mod+s",
      run: store,
      disabled: titled ? undefined : t`Give the report a title first`,
    },
    {
      id: "report:undo",
      title: t`Undo`,
      group,
      shortcut: "mod+z",
      run: edit.undo,
      disabled: edit.canUndo ? undefined : t`Nothing to undo`,
    },
    {
      id: "report:redo",
      title: t`Redo`,
      group,
      shortcut: "mod+shift+z",
      run: edit.redo,
      disabled: edit.canRedo ? undefined : t`Nothing to redo`,
    },
    {
      id: "report:duplicate",
      title: t`Duplicate the tile`,
      group,
      shortcut: "mod+d",
      run: () => chosen && add(chosen.item, chosen.id),
      disabled: none,
    },
    {
      id: "report:remove",
      title: t`Remove the tile`,
      group,
      shortcut: "delete",
      run: () => chosen && remove(chosen.id),
      disabled: none,
    },
    {
      id: "report:deselect",
      title: t`Choose no tile`,
      group,
      shortcut: "escape",
      run: () => setSelected(null),
      disabled: none,
    },
    ...KINDS.map(({ label, item }) => ({
      id: `report:add-${label}`,
      title: t`Add a ${label.toLowerCase()}`,
      group,
      run: () => begin(item),
    })),
  ]);

  return (
    <Page>
      <HeaderActions wrap>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button size="sm" variant="outline">
              <PlusIcon /> <Trans>Add</Trans>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="end"
            // The focus goes to what was added, and not back to the button.
            onCloseAutoFocus={(event) => event.preventDefault()}
          >
            {KINDS.map(({ label, icon: Icon, item }) => (
              <DropdownMenuItem key={label} onSelect={() => begin(item)}>
                <Icon /> {label}
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem disabled={!draft.tiles.some(({ item }) => item.type !== "text")} onSelect={filterAdd}>
              <ListFilterIcon /> <Trans>Filter for readers</Trans>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <IconButton label={t`Undo (${shortcutKeys("mod+z").join("")})`} disabled={!edit.canUndo} onClick={edit.undo}>
          <Undo2Icon />
        </IconButton>
        {/* A phone has no room for it. */}
        <span className="max-sm:hidden">
          <IconButton
            label={t`Redo (${shortcutKeys("mod+shift+z").join("")})`}
            disabled={!edit.canRedo}
            onClick={edit.redo}
          >
            <Redo2Icon />
          </IconButton>
        </span>
        <ReportSettings draft={draft} onChange={edit.set} />
        <Button size="sm" variant="outline" onClick={() => (changed ? setLeaving(true) : onClose())}>
          <Trans>Cancel</Trans>
        </Button>
        <Button size="sm" disabled={save.isPending || !titled} onClick={store}>
          <SaveIcon /> <Trans>Save</Trans>
        </Button>
      </HeaderActions>
      <div className="min-w-0 space-y-1">
        <input
          aria-label={t`Title of the report`}
          aria-invalid={!titled}
          className="-mx-2 block w-[calc(100%+1rem)] rounded-md bg-transparent px-2 text-2xl font-extrabold tracking-tight outline-none hover:bg-muted focus:bg-muted focus-visible:ring-2 focus-visible:ring-ring aria-invalid:ring-2 aria-invalid:ring-destructive"
          value={draft.title}
          placeholder={t`Title of the report`}
          onChange={(event) => edit.set({ title: event.target.value }, "title")}
        />
        <textarea
          aria-label={t`Description of the report`}
          rows={1}
          className="-mx-2 block field-sizing-content w-[min(42rem,100%)] resize-none rounded-md bg-transparent px-2 text-sm text-muted-foreground outline-none hover:bg-muted focus:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
          value={draft.description}
          placeholder={t`Add a description`}
          onChange={(event) => edit.set({ description: event.target.value }, "description")}
        />
      </div>
      <FilterEditor
        filters={draft.filters}
        items={itemsOf(draft)}
        open={filter}
        onOpen={setFilter}
        onChange={(filters, about) => edit.set({ filters }, about)}
      />
      <Problem error={error} blocked={undefined} />
      {draft.tiles.length ? (
        <ReportCanvas
          tiles={draft.tiles}
          rowsOf={rowsOf}
          selected={selected}
          onSelect={setSelected}
          nameOf={nameOf}
          onArrange={edit.arrange}
          onChange={edit.change}
          actionsOf={({ id, item }, places) => ({
            edit: () => setOpened({ id, item }),
            duplicate: () => add(item, id),
            copy: () => void clipboard.copy(item),
            remove: () => remove(id),
            change: (change) => edit.change(id, change),
            widen: (width) => {
              const at = draft.tiles.findIndex((tile) => tile.id === id);
              edit.arrange(
                places.map((place, index) =>
                  index === at ? { ...place, width, x: Math.min(place.x, 12 - width) } : place,
                ),
              );
            },
          })}
        >
          {({ item }, tileEdit) => (
            <ReportItemCard
              item={item}
              answer={answerOf(item) ?? oldOf(item)}
              hidden={hidden}
              pending={pending}
              aged={false}
              edit={tileEdit}
            />
          )}
        </ReportCanvas>
      ) : (
        <EmptyState
          icon={PresentationIcon}
          title={t`Nothing on this report yet`}
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {KINDS.map(({ label, icon: Icon, item }) => (
                <Button key={label} variant="outline" size="sm" onClick={() => begin(item)}>
                  <Icon /> {label}
                </Button>
              ))}
            </div>
          }
        >
          <Trans>
            Start with a chart, a number, a table, or a text. Afterwards, drag it where it belongs, and pull at its
            edges to change its size.
          </Trans>
        </EmptyState>
      )}
      {opened && (
        <ItemDialog
          item={opened.item}
          isNew={opened.id === undefined}
          onClose={() => setOpened(null)}
          onDone={(item) => {
            if (opened.id === undefined) add(item);
            else edit.change(opened.id, replaced(opened.item, item));
            setOpened(null);
          }}
        />
      )}
      <Confirm
        open={leaving}
        onOpenChange={setLeaving}
        title={t`Discard your changes?`}
        description={t`The report stays as it was before you began to edit it.`}
        action={t`Discard`}
        destructive
        onConfirm={onClose}
      />
      <UnsavedGuard
        unsaved={changed}
        warning={(next, current) =>
          (next.pathname !== current.pathname || branchKey(next) !== branchKey(current) || !next.search.edit) &&
          t`The edits of this report are not saved. Leaving it discards them.`
        }
      />
    </Page>
  );
}

/** The whole of a new item as a change of the old one, whose other settings go away. */
const replaced = (before: ReportItem, after: ReportItem): Partial<ReportItem> => ({
  ...Object.fromEntries(Object.keys(before).map((key) => [key, undefined])),
  ...after,
});
