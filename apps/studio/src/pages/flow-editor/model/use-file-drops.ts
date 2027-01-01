import { t } from "@lingui/core/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type DragEvent, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { datasetAdd, type Files, type FlowGraph, nodeSet, type Value } from "@/entities/flow";
import { errorText, uploadCreate, uploadListOptions } from "@/shared/api";
import { lookNotes, namesSeen, useFileLook } from "@/widgets/node-form";

import {
  columnsMoved,
  datasetNamed,
  type Dropped,
  droppedOn,
  type DropWay,
  optionsKept,
  uploadFree,
  uploadOf,
} from "./file-drops";

const DATA_FILE = /\.(parquet|csv|tsv|ndjson|jsonl|json|xlsx|xls|ods|arrow|ipc|feather|avro)$/i;
/** The endings that the picker of files offers. */
export const DATA_FILES = ".parquet,.csv,.tsv,.ndjson,.jsonl,.json,.xlsx,.xls,.ods,.arrow,.ipc,.feather,.avro";

type Props = {
  graph: FlowGraph;
  /** The columns that each dataset has now. */
  schemas: Record<string, Record<string, string>>;
  /** The flow file that new datasets go to. */
  file: string;
  locked: string | undefined;
  edit: (change: (files: Files) => Files) => void;
  onDataset: (name: string) => void;
};

/** A Mac takes ä apart into a letter and its dots, and the server puts it together. */
const named = (file: File) => {
  const name = file.name.normalize("NFC");
  return name === file.name ? file : new File([file], name, { type: file.type });
};

const files = (event: DragEvent) => event.dataTransfer.types.includes("Files");

/** The card under the pointer. React Flow writes its id on it. */
const cardAt = (event: DragEvent) =>
  event.target instanceof Element
    ? (event.target.closest(".react-flow__node")?.getAttribute("data-id") ?? undefined)
    : undefined;

/** Files that somebody drops on the canvas, or picks for it: new ones, and ones that take the place of others. */
export function useFileDrops({ graph, schemas, file: writeTo, locked, edit, onDataset }: Props) {
  const { path } = useEnvironment();
  const client = useQueryClient();
  const look = useFileLook();
  /** The dataset under a file that is being dragged, or an empty text beside all of them. */
  const [over, setOver] = useState<string>();
  const [dropped, setDropped] = useState<Dropped>();
  const taken = graph.nodes.map((node) => node.name);

  const send = async (file: File, name: string) => {
    const sent = name === file.name ? file : new File([file], name, { type: file.type });
    const { data } = await uploadCreate({ path, body: { file: sent }, throwOnError: true });
    return { name: data.name, found: await look("project", data.name) };
  };

  const save = useMutation({
    mutationFn: async ({ file, way, dropped: old }: { file: File; way: DropWay; dropped?: Dropped }) => {
      const uploads = await client.fetchQuery({ ...uploadListOptions({ path }), staleTime: 0 });
      const names = uploads.files.map((item) => item.name);
      const sent = await send(file, way === "replace" && old ? old.before : uploadFree(file.name, names));
      return { ...sent, way, old };
    },
    onMutate: ({ file }) => ({ note: toast.loading(t`Reading ${file.name}…`) }),
    onSuccess: async ({ name, found, way, old }, _, { note }) => {
      const dataset = way === "add" ? undefined : old?.dataset;
      const node = dataset ? graph.byName[dataset] : undefined;
      if (node && dataset) {
        const options = optionsKept(node.value, name) ?? (way === "switch" ? found?.options : undefined);
        if (way === "switch")
          edit((before) => {
            const moved = nodeSet(nodeSet(before, dataset, ["path"], name), dataset, ["format"], undefined);
            return nodeSet(moved, dataset, ["options"], options && Object.keys(options).length ? options : undefined);
          });
        const now = found ? namesSeen(found, (options ?? {}) as Value) : [];
        const { gone, fresh } = columnsMoved(Object.keys(schemas[dataset] ?? {}), now);
        const notes = [
          ...(gone.length ? [t`Columns that are gone: ${gone.join(", ")}.`] : []),
          ...(fresh.length ? [t`Columns that are new: ${fresh.join(", ")}.`] : []),
        ];
        const title = way === "replace" ? t`${name} is replaced` : t`${dataset} reads ${name} now`;
        (gone.length ? toast.warning : toast.success)(title, { id: note, description: notes.join(" ") });
      } else {
        const title = datasetNamed(name, taken);
        const options = found && Object.keys(found.options).length ? { options: found.options } : {};
        edit((before) => datasetAdd(before, writeTo, title, { connection: "project", path: name, ...options }));
        onDataset(title);
        const notes = found ? lookNotes(found, name) : [];
        (found?.unsure.length ? toast.warning : toast.success)(t`${name} is uploaded and added as a dataset`, {
          id: note,
          description: notes.join(" "),
        });
      }
      // The same flow reads other rows now.
      await client.invalidateQueries();
    },
    onError: (error, _, context) => void toast.error(errorText(error), context ? { id: context.note } : undefined),
  });

  const take = async (picked: File, onto?: string) => {
    const file = named(picked);
    const uploads = await client.fetchQuery({ ...uploadListOptions({ path }), staleTime: 0 }).catch(() => undefined);
    const found = droppedOn(graph, file, onto, uploads?.files.map((item) => item.name) ?? []);
    if (found) setDropped(found);
    else save.mutate({ file, way: "add" });
  };

  return {
    /** What a file would do that is let go of here. */
    notice:
      over === undefined || locked
        ? undefined
        : over
          ? t`Drop it here as the new file of ${over}`
          : t`Drop it here to add a dataset`,
    dropped,
    close: () => setDropped(undefined),
    decide: (way: DropWay) => {
      if (dropped) save.mutate({ file: dropped.file, way, dropped });
    },
    take,
    handlers: {
      onDragOver: (event: DragEvent) => {
        event.preventDefault();
        if (!files(event)) return;
        const card = cardAt(event);
        setOver(card && uploadOf(graph.byName[card]) ? card : "");
      },
      onDragLeave: (event: DragEvent) => {
        const inside = event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget);
        if (!inside) setOver(undefined);
      },
      onDrop: (event: DragEvent) => {
        event.preventDefault();
        setOver(undefined);
        if (locked) return void toast.error(locked);
        const accepted = [...event.dataTransfer.files].filter((file) => DATA_FILE.test(file.name));
        const [first, ...others] = accepted;
        if (!first) return void toast.error(t`Drop a data file, such as Parquet, CSV or Excel`);
        // Several files at once are several datasets, wherever they land.
        if (others.length) for (const file of accepted) save.mutate({ file: named(file), way: "add" });
        else void take(first, cardAt(event));
        return undefined;
      },
    },
  };
}
