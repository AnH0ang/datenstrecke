import {
  type Announcements,
  closestCenter,
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { t } from "@lingui/core/macro";
import { cn } from "cn";
import { GripVerticalIcon } from "lucide-react";
import { createContext, type ReactNode, use } from "react";

type Row = ReturnType<typeof useSortable>;
const RowContext = createContext<Row | null>(null);

/** A list whose rows can be dragged up and down, with the pointer or with the space bar and the arrow keys. */
export function Sortable<T extends string | number>({
  ids,
  onMove,
  children,
}: {
  ids: T[];
  /** The row `id` was dropped on the place of the row `over`. */
  onMove: (id: T, over: T) => void;
  children: ReactNode;
}) {
  const sensors = useSensors(
    // A click stays a click.
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const end = ({ active, over }: DragEndEvent) => {
    if (over && over.id !== active.id) onMove(active.id as T, over.id as T);
  };
  // What a screen reader says. The ids of the rows would mean nothing there.
  const place = (id: string | number | undefined) => t`place ${ids.indexOf(id as T) + 1} of ${ids.length}`;
  const announcements: Announcements = {
    onDragStart: ({ active }) => t`Picked up from ${place(active.id)}`,
    // A row that is picked up is at once over its own place.
    onDragOver: ({ active, over }) =>
      over ? (over.id === active.id ? t`Picked up from ${place(over.id)}` : t`Moved to ${place(over.id)}`) : undefined,
    onDragEnd: ({ over }) => t`Dropped at ${place(over?.id)}`,
    onDragCancel: ({ active }) => t`Back at ${place(active.id)}`,
  };
  return (
    <DndContext
      accessibility={{ announcements }}
      sensors={sensors}
      collisionDetection={closestCenter}
      modifiers={[({ transform }) => ({ ...transform, x: 0 })]}
      onDragEnd={end}
    >
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        {children}
      </SortableContext>
    </DndContext>
  );
}

/** One row of the list. The mouse can take it anywhere, a finger and the keyboard take it by its grip. */
export function SortableRow({
  id,
  disabled = false,
  className,
  children,
}: {
  id: string | number;
  disabled?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const row = useSortable({ id, disabled });
  const { transform, transition, isDragging } = row;
  return (
    <RowContext value={row}>
      <div
        ref={row.setNodeRef}
        style={{ transform: transform ? `translate3d(0, ${transform.y}px, 0)` : undefined, transition }}
        className={cn(className, isDragging && "relative z-10 opacity-80")}
        onPointerDown={(event) => {
          // A menu of the row is elsewhere on the page, but its events arrive here too.
          const inside = event.currentTarget.contains(event.target as Node);
          if (event.pointerType === "mouse" && inside) row.listeners?.onPointerDown?.(event);
        }}
      >
        {children}
      </div>
    </RowContext>
  );
}

export function SortableGrip({ label, className }: { label: string; className?: string }) {
  const row = use(RowContext);
  if (!row) return null;
  return (
    <button
      type="button"
      ref={row.setActivatorNodeRef}
      {...row.attributes}
      {...row.listeners}
      aria-label={label}
      className={cn(
        "flex shrink-0 cursor-grab touch-none items-center justify-center rounded-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring active:cursor-grabbing",
        className,
      )}
    >
      <GripVerticalIcon className="size-3.5" />
    </button>
  );
}
