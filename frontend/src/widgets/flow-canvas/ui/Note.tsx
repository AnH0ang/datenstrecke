import { t } from "@lingui/core/macro";
import { type Node, type NodeProps, useViewportStore, type ViewportStore } from "@xyflow/react";
import { cn } from "cn";
import { CheckIcon, Trash2Icon } from "lucide-react";
import { type FocusEvent, memo, useState } from "react";

import { NOTE_COLORS, type NoteColor } from "@/entities/flow";
import { IconButton } from "@/shared/kit";

import type { CanvasNote } from "../model/types";

export type NoteNode = Node<
  {
    note: CanvasNote;
    editable: boolean;
    /** It was just added, so it waits for its text. */
    fresh: boolean;
    onChange: (id: string, change: { text?: string; color?: NoteColor }) => void;
    onDelete: (id: string) => void;
  },
  "note"
>;

/** What is typed can be read however far the canvas is zoomed out. */
const readable = (state: ViewportStore) => Math.max(1, 1 / state.transform[2]);
/** Room to write a second thought. */
const MIN_HEIGHT = 100;

/** A remark on the canvas. A click opens it for writing, and it is saved as soon as the focus leaves it. */
export const Note = memo(function Note({ data }: NodeProps<NoteNode>) {
  const { note, editable, fresh, onChange, onDelete } = data;
  const [text, setText] = useState<string | null>(fresh && editable ? note.text : null);
  const close = () => {
    if (text === null) return;
    setText(null);
    if (!text.trim()) onDelete(note.id);
    else if (text !== note.text) onChange(note.id, { text: text.trim() });
  };
  const scale = useViewportStore(readable);
  const leave = (event: FocusEvent<HTMLElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
  };
  const open = () => setText(note.text);
  const paper = { background: `var(--note-${note.color})` };
  if (text === null) {
    const look = "h-full w-full overflow-hidden border px-3 py-2 text-left wrap-break-word whitespace-pre-wrap";
    return (
      <div className="on-bright h-full w-full text-[13px] leading-5">
        {editable ? (
          <button
            type="button"
            aria-label={t`Note: ${note.text}`}
            className={cn(look, "block outline-none focus-visible:shadow-[0_0_0_3px_var(--main)]")}
            style={paper}
            onClick={open}
            onKeyDown={(event) => {
              if (event.key !== "Delete" && event.key !== "Backspace") return;
              event.stopPropagation();
              onDelete(note.id);
            }}
          >
            {note.text}
          </button>
        ) : (
          <p role="note" className={look} style={paper}>
            {note.text}
          </p>
        )}
      </div>
    );
  }
  return (
    <div
      className="nodrag on-bright relative h-full w-full origin-top-left text-[13px] leading-5"
      style={{ transform: `scale(${scale})`, minHeight: MIN_HEIGHT }}
      onBlur={leave}
    >
      <textarea
        // The note was opened to be written in.
        autoFocus
        aria-label={t`Text of the note`}
        placeholder={t`What should others know?`}
        className="nodrag nopan nowheel absolute inset-0 h-full w-full resize-none border px-3 py-2 shadow-[0_0_0_3px_var(--main)] outline-none"
        style={paper}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onFocus={(event) => event.target.setSelectionRange(text.length, text.length)}
        onKeyDown={(event) => {
          event.stopPropagation();
          if (event.key === "Escape" || (event.key === "Enter" && (event.metaKey || event.ctrlKey))) close();
        }}
      />
      <div className="nodrag nopan absolute top-full left-0 z-10 mt-2 flex items-center gap-1.5 rounded-lg border bg-popover p-1.5 shadow-sm">
        {NOTE_COLORS.map((color) => (
          <button
            key={color}
            type="button"
            aria-label={t`Colour ${color}`}
            aria-pressed={color === note.color}
            className="flex size-6 items-center justify-center rounded-full border"
            style={{ background: `var(--note-${color})` }}
            // The text keeps the focus.
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => onChange(note.id, { color })}
          >
            {color === note.color && <CheckIcon className="size-3.5" strokeWidth={3} />}
          </button>
        ))}
        <IconButton
          label={t`Delete the note`}
          size="icon-xs"
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            setText(null);
            onDelete(note.id);
          }}
        >
          <Trash2Icon />
        </IconButton>
      </div>
    </div>
  );
});
