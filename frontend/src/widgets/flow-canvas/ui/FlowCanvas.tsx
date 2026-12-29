import { t } from "@lingui/core/macro";
import {
  Background,
  BackgroundVariant,
  type Connection,
  type FinalConnectionState,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  type OnNodesChange,
  type OnConnectStartParams,
  SelectionMode,
  useReactFlow,
} from "@xyflow/react";
import { cn } from "cn";
import { MaximizeIcon, ZoomInIcon, ZoomOutIcon } from "lucide-react";
import {
  type ReactNode,
  type Ref,
  type RefObject,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { nodeColor, type NoteColor } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import {
  type Direction,
  frameAround,
  GRID,
  type Layout,
  type LayoutGraph,
  layoutRun,
  type Point,
  type Positions,
  routeKey,
  snap,
} from "@/shared/lib/layout";

import { type Box, boxAt, boxNear, draftBox, landing, shiftInto, spotBehind } from "../model/draft";
import { BODY, handlesOf, IN, noteSize, OUT, sizeOf } from "../model/geometry";
import { follow, useMoved } from "../model/moved";
import type { CanvasCard, CanvasDraft, CanvasEdge, CanvasNote, Side } from "../model/types";
import { PRESS } from "./AddPort";
import { Card, type CardNode } from "./Card";
import { Draft, type DraftNode } from "./Draft";
import { Frame, type FrameNode } from "./Frame";
import type { AnyNode } from "./nodes";
import { Note, type NoteNode } from "./Note";
import { pictureOf } from "./Picture";
import { Pull } from "./Pull";
import { Wire, type WireEdge } from "./Wire";

const nodeTypes = { card: Card, draft: Draft, frame: Frame, note: Note };
const NO_NOTES: CanvasNote[] = [];
const edgeTypes = { wire: Wire };

// Room for what floats on the canvas.
const FIT = { padding: { x: "24px", top: "56px", bottom: "80px" }, maxZoom: 1, duration: 200 } as const;
const SNAP: [number, number] = [GRID, GRID];
const MAP = { width: 160, height: 100 };

const DRAFT = "draft:new";
/** The size of a draft on a wire, and the room that is kept free around any draft when it is brought into view. */
const [SPOT, MARGIN] = [28, 40];

export type FlowCanvasHandle = {
  fit: (ids?: string[]) => void;
  /** Move the view to a card. One that is about to appear is waited for. */
  center: (id: string) => void;
  tidy: () => void;
  zoom: (step: number) => void;
  /** Bring a card that is about to appear into view. If its wire was let go at a point, it goes near that point. */
  expect: (id: string, from?: string, at?: Point) => void;
  /** Put a card or a note at a point, as if somebody had dragged it there. */
  put: (id: string, at: Point) => void;
  /** Everything on the canvas as an SVG file. Empty while the layout is being computed. */
  picture: () => string;
};

type Props = {
  cards: CanvasCard[];
  edges: CanvasEdge[];
  notes?: CanvasNote[];
  /** The note that was just added, which opens for writing. */
  freshNote?: string | undefined;
  selected: string[];
  direction?: Direction;
  editable?: boolean;
  /** The canvas belongs to one graph. Another id fits the view again. */
  graphId: string;
  /** Where the browser keeps the cards that were moved by hand. Without it, cards stay where the layout puts them. */
  positionsKey?: string;
  toolbar?: ReactNode;
  /** Stands above the toolbar for as long as it is needed. */
  above?: ReactNode;
  /** Shown at the top left. */
  status?: ReactNode;
  notice?: ReactNode;
  minimap?: boolean;
  onSelect: (ids: string[]) => void;
  onOpen?: (id: string) => void;
  onMenu?: (id: string, at: Point) => void;
  /** The empty canvas was clicked with the right button. `near` is the card next to the point. */
  onPaneMenu?: (at: Point, place: Point, near: string | undefined) => void;
  onGroupToggle?: (group: string) => void;
  onGroupOpen?: (group: string) => void;
  onGroupMenu?: (group: string, at: Point) => void;
  onUnfold?: (id: string, side: Side) => void;
  onNoteChange?: (id: string, change: { text?: string; color?: NoteColor }) => void;
  onNoteDelete?: (id: string) => void;
  /** A wire from a dataset was let go on a transform. `port` is null when it was not let go on a port. */
  onConnect?: (data: string, transform: string, port: string | null) => void;
  /** The port of a dataset was clicked, or its wire was let go on the empty canvas, which then gives the place. */
  onConnectNew?: (data: string, at?: Point) => void;
  onInsert?: (edge: CanvasEdge, at: Point) => void;
  draft?: CanvasDraft | undefined;
  onDraftClose?: () => void;
  onEdgesDelete?: (edge: CanvasEdge) => void;
  connectionProblem?: (source: string, target: string, port: string | null) => string | null;
  onRefused?: (reason: string) => void;
  ref?: Ref<FlowCanvasHandle>;
};

/** Where the input of a new card is to go, by the name of the card. */
type Hint = { id: string; at: Point };

/** The corner of a new card whose input is at a point. */
function hintOf(graph: LayoutGraph, hint: Hint | null): Positions {
  const node = hint && graph.nodes.find((item) => item.id === hint.id);
  if (!node) return {};
  const port = graph.edges.find((edge) => edge.target === node.id)?.to;
  const side = (node.inputs?.find((input) => input.id === port) ?? node.inputs?.[0])?.at ?? 0;
  const { x, y } = hint.at;
  return { [node.id]: graph.direction === "DOWN" ? { x: x - side, y } : { x, y: y - side } };
}

/**
 * Positions and wires of a graph. Only structure triggers a layout, and an edit is seeded with what is on screen. With
 * a hint, a new card starts out at a point, so that the layout keeps it near there and makes room around it.
 */
function useLayout(graph: LayoutGraph, graphId: string, hint: RefObject<Hint | null>) {
  type Found = { id: string; round: number } & Layout;
  const [state, setState] = useState<Found | null>(null);
  const [round, setRound] = useState(0);
  const structure = JSON.stringify([graph, round]);
  const last = useRef<Found | null>(null);
  useEffect(() => {
    let live = true;
    const same =
      last.current?.id === graphId && last.current.round === round && Object.keys(last.current.positions).length > 0;
    const seed = same ? { ...last.current?.positions, ...hintOf(graph, hint.current) } : undefined;
    void layoutRun(graph, seed).then((found) => {
      if (!live) return;
      last.current = { id: graphId, round, ...found };
      setState(last.current);
    });
    return () => {
      live = false;
    };
    // `structure` holds the whole graph.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [structure, graphId]);
  const shown = state?.id === graphId ? state : null;
  return {
    positions: shown?.positions ?? null,
    routes: shown?.routes ?? null,
    /** How often the graph on screen was tidied. */
    round: shown?.round ?? 0,
    tidy: () => setRound((before) => before + 1),
  };
}

function Canvas(props: Props) {
  const {
    cards,
    edges,
    notes = NO_NOTES,
    freshNote,
    selected,
    direction = "RIGHT",
    editable = false,
    graphId,
    toolbar,
    above,
    notice,
    status,
    minimap = true,
    draft,
    ref,
  } = props;
  const flow = useReactFlow();
  const [from, setFrom] = useState<string | null>(null);
  const latest = useRef(props);
  latest.current = props;

  const vertical = direction === "DOWN";
  /** The handles at the two ends of a wire. A transform has one per port, anything else one per side. */
  const ends = useMemo(() => {
    const plain = new Set(
      cards.filter((card) => card.role === "dataset" || card.look !== undefined).map((card) => card.id),
    );
    return (edge: CanvasEdge) => ({
      from: plain.has(edge.source) ? OUT : edge.port,
      to: plain.has(edge.target) ? IN : edge.port,
    });
  }, [cards]);
  const graph = useMemo<LayoutGraph>(
    () => ({
      direction,
      nodes: [
        ...cards.map((card) => ({
          id: card.id,
          size: sizeOf(card),
          group: card.group,
          ...handlesOf(card, vertical),
        })),
        ...notes.map((note) => ({ id: note.id, size: noteSize(note.text), group: note.group, about: note.about })),
      ],
      edges: [
        ...new Map(
          edges.map((edge) => [
            `${edge.source}>${edge.target}:${edge.port}`,
            { source: edge.source, target: edge.target, ...ends(edge) },
          ]),
        ).values(),
      ],
    }),
    [cards, edges, notes, direction, vertical, ends],
  );
  const layoutId = `${graphId}|${direction}`;
  const hasMap = minimap && cards.length > 8;
  const hint = useRef<Hint | null>(null);
  const { positions, routes, round, tidy } = useLayout(graph, layoutId, hint);
  const movable = props.positionsKey !== undefined;
  const { moved, latest: movedNow, move, clear } = useMoved(movable ? `${props.positionsKey}|${direction}` : undefined);

  // A node that was just added comes along with an input that was moved. Before the paint, so that it does not jump.
  const laid = useRef<{ id: string; positions: Positions } | null>(null);
  useLayoutEffect(() => {
    if (!positions) return;
    const before = laid.current?.id === layoutId ? laid.current.positions : null;
    laid.current = { id: layoutId, positions };
    if (!movable || !before || before === positions) return;
    const next = follow(graph, before, positions, movedNow());
    if (Object.keys(next).length) move(next, true);
    // Only a new layout places new nodes.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [positions]);

  const toggle = useCallback((group: string) => latest.current.onGroupToggle?.(group), []);
  const open = useCallback((group: string) => latest.current.onGroupOpen?.(group), []);
  const groupMenu = useCallback((group: string, at: Point) => latest.current.onGroupMenu?.(group, at), []);
  const unfold = useCallback((id: string, side: Side) => latest.current.onUnfold?.(id, side), []);
  const noteChange = useCallback<NoteNode["data"]["onChange"]>((id, to) => latest.current.onNoteChange?.(id, to), []);
  const noteDelete = useCallback((id: string) => latest.current.onNoteDelete?.(id), []);
  const add = useCallback((id: string) => latest.current.onConnectNew?.(id), []);
  const insert = useCallback((edge: CanvasEdge, at: Point) => latest.current.onInsert?.(edge, at), []);
  const groupsOpen = Boolean(props.onGroupOpen);
  const groupsAct = Boolean(props.onGroupMenu);

  // Apart from the positions, so that a drag renders no card but the one that moves.
  const datas = useMemo(() => {
    const carried = from === null ? null : (cards.find((card) => card.id === from)?.type ?? null);
    const read = new Set(edges.map((edge) => edge.source));
    return new Map<string, CardNode["data"]>(
      cards.map((card) => [
        card.id,
        {
          card,
          connectable: editable && card.look === undefined,
          vertical,
          refused:
            from !== null && from !== card.id && Boolean(latest.current.connectionProblem?.(from, card.id, null)),
          carried,
          readable: card.role === "dataset" && !card.closed,
          last: !read.has(card.id),
          onAdd: add,
          onUnfold: unfold,
        },
      ]),
    );
  }, [cards, edges, editable, vertical, from, add, unfold]);

  const placedNodes = useMemo<(CardNode | FrameNode | NoteNode)[]>(() => {
    if (!positions) return [];
    const shown: CardNode[] = cards.flatMap((card) => {
      const [position, data] = [moved[card.id] ?? positions[card.id], datas.get(card.id)];
      if (!position || !data) return [];
      const size = sizeOf(card);
      return [
        { id: card.id, type: "card", position, ...size, measured: size, data, selected: selected.includes(card.id) },
      ];
    });
    const remarks = notes.flatMap((note): NoteNode[] => {
      const laid = positions[note.id];
      if (!laid) return [];
      // A note goes along with its card until it is moved itself.
      const [card, now] = [positions[note.about ?? ""], moved[note.about ?? ""]];
      const beside = card && now ? { x: laid.x + now.x - card.x, y: laid.y + now.y - card.y } : laid;
      const size = noteSize(note.text);
      return [
        {
          id: note.id,
          type: "note",
          position: moved[note.id] ?? beside,
          ...size,
          measured: size,
          data: { note, editable, fresh: note.id === freshNote, onChange: noteChange, onDelete: noteDelete },
          selectable: false,
          focusable: false,
        },
      ];
    });
    // A frame is drawn around where its members are now, so it follows a member that is dragged.
    const members = new Map<string, Box[]>();
    for (const node of [...shown, ...remarks]) {
      const group = node.type === "card" ? node.data.card.group : node.data.note.group;
      const box = { ...node.position, width: node.width ?? 0, height: node.height ?? 0 };
      if (group) members.set(group, [...(members.get(group) ?? []), box]);
    }
    const frames: FrameNode[] = [...members].map(([group, inside]) => {
      const { x, y, width, height } = frameAround(inside);
      return {
        id: `frame:${group}`,
        type: "frame",
        position: { x, y },
        width,
        height,
        measured: { width, height },
        data: {
          label: group,
          onToggle: toggle,
          onOpen: groupsOpen ? open : undefined,
          onMenu: groupsAct ? groupMenu : undefined,
        },
        selectable: false,
        draggable: false,
        focusable: false,
        zIndex: -1,
      };
    });
    // A note is on top of what it was dragged over. React Flow raises a selected card by a thousand.
    return [
      ...frames,
      ...shown.map((node) => ({ ...node, zIndex: 1 })),
      ...remarks.map((node) => ({ ...node, zIndex: 1002 })),
    ];
  }, [
    cards,
    notes,
    freshNote,
    editable,
    datas,
    positions,
    moved,
    selected,
    toggle,
    open,
    groupsOpen,
    groupMenu,
    groupsAct,
    noteChange,
    noteDelete,
  ]);

  const boxes = useMemo(
    () =>
      placedNodes.flatMap((node): (Box & { id: string })[] =>
        node.type === "card" ? [{ id: node.id, ...node.position, ...sizeOf(node.data.card) }] : [],
      ),
    [placedNodes],
  );
  const view = useRef<HTMLDivElement>(null);
  const [drafted, draftFrom, draftAt, onWire] = [draft !== undefined, draft?.from, draft?.at, draft?.onWire ?? false];
  /** Where the draft is. It stays there while the picker beside it changes and while the canvas moves. */
  const spot = useMemo<Box | null>(() => {
    if (!drafted) return null;
    if (onWire && draftAt) return { x: draftAt.x - SPOT / 2, y: draftAt.y - SPOT / 2, width: SPOT, height: SPOT };
    const source = boxes.find((box) => box.id === draftFrom);
    if (draftAt) return draftBox(draftAt, vertical);
    if (source) return draftBox(spotBehind(source, boxes, vertical), vertical);
    const room = view.current?.getBoundingClientRect() ?? new DOMRect();
    return draftBox(
      flow.screenToFlowPosition({ x: room.x + room.width / 2, y: room.y + room.height / 3 }, { snapToGrid: true }),
      vertical,
    );
  }, [drafted, draftFrom, draftAt, onWire, boxes, vertical, flow]);
  const closeDraft = useCallback(() => latest.current.onDraftClose?.(), []);
  const picker = draft?.picker;
  const nodes = useMemo<AnyNode[]>(() => {
    if (!spot) return placedNodes;
    const { x, y, width, height } = spot;
    const node: DraftNode = {
      id: DRAFT,
      type: "draft",
      position: { x, y },
      width,
      height,
      measured: { width, height },
      data: { vertical, small: onWire, picker, onClose: closeDraft },
      selectable: false,
      draggable: false,
      focusable: false,
      zIndex: 2,
    };
    return [...placedNodes, node];
  }, [placedNodes, spot, vertical, onWire, picker, closeDraft]);

  /** The view moves only when a box is not in it. Behind the last card of a flow there may be no room on the screen. */
  const reveal = useCallback(
    ({ x, y, width, height }: Box) => {
      const room = view.current?.getBoundingClientRect();
      if (!room) return;
      const now = flow.getViewport();
      const [left, top] = [x * now.zoom + now.x, y * now.zoom + now.y];
      const box = { x: left, y: top, width: width * now.zoom, height: height * now.zoom };
      const by = shiftInto(box, room, MARGIN);
      if (by.x || by.y) void flow.setViewport({ ...now, x: now.x + by.x, y: now.y + by.y }, { duration: 200 });
    },
    [flow],
  );
  useEffect(() => {
    if (spot) reveal(spot);
  }, [spot, reveal]);
  /** The text of a card can be read at this zoom. */
  const centerOn = useCallback(
    ({ x, y, width, height }: Box) =>
      void flow.setCenter(x + width / 2, y + height / 2, { zoom: Math.max(flow.getZoom(), 0.75), duration: 200 }),
    [flow],
  );
  const awaited = useRef<string | null>(null);
  useEffect(() => {
    const box = boxes.find((item) => item.id === awaited.current);
    if (!box) return undefined;
    awaited.current = null;
    // A graph that changes its shape is brought into view as a whole first.
    const later = setTimeout(() => centerOn(box), 50);
    return () => clearTimeout(later);
  }, [boxes, centerOn]);
  const expected = useRef<string | null>(null);
  useEffect(() => {
    const box = boxes.find((item) => item.id === expected.current);
    if (!box) return;
    [expected.current, hint.current] = [null, null];
    reveal(box);
  }, [boxes, reveal]);

  const wires = useMemo<WireEdge[]>(() => {
    const dimmed = new Set(cards.filter((card) => card.dimmed || card.disabled).map((card) => card.id));
    const real = new Set(cards.filter((card) => card.look === undefined).map((card) => card.id));
    // The layout knows a way for a wire as long as both of its cards are where the layout put them.
    const still = (id: string) => {
      const [now, laid] = [moved[id], positions?.[id]];
      return !now || (now.x === laid?.x && now.y === laid.y);
    };
    const drawn = edges.map((edge): WireEdge => ({
      id: `${edge.source}>${edge.target}:${edge.port}`,
      type: "wire",
      source: edge.source,
      sourceHandle: ends(edge).from,
      target: edge.target,
      targetHandle: ends(edge).to,
      data: {
        edge,
        vertical,
        route:
          still(edge.source) && still(edge.target)
            ? routes?.[routeKey({ source: edge.source, target: edge.target, ...ends(edge) })]
            : undefined,
        dimmed: dimmed.has(edge.source) || dimmed.has(edge.target),
        // A transform is put in front of an input. What a transform writes stays next to it.
        onInsert: editable && edge.side === "in" && real.has(edge.source) && real.has(edge.target) ? insert : undefined,
      },
    }));
    if (!drafted || onWire || !draftFrom) return drawn;
    const edge: CanvasEdge = {
      source: draftFrom,
      target: DRAFT,
      port: IN,
      side: "in",
      kind: cards.find((card) => card.id === draftFrom)?.type,
    };
    const ghost: WireEdge = {
      id: DRAFT,
      type: "wire",
      source: draftFrom,
      sourceHandle: OUT,
      target: DRAFT,
      targetHandle: IN,
      selectable: false,
      data: { edge, vertical, dimmed: false },
    };
    return [...drawn, ghost];
  }, [edges, cards, editable, insert, ends, routes, positions, moved, vertical, drafted, draftFrom, onWire]);

  const zoom = (step: number) => void (step > 0 ? flow.zoomIn({ duration: 150 }) : flow.zoomOut({ duration: 150 }));
  useImperativeHandle(ref, () => ({
    fit: (ids) => void flow.fitView(ids?.length ? { ...FIT, nodes: ids.map((id) => ({ id })) } : FIT),
    center: (id) => {
      const box = boxes.find((item) => item.id === id);
      if (box) centerOn(box);
      else awaited.current = id;
    },
    // Back to what the layout computes: what was moved by hand is forgotten.
    tidy: () => {
      clear();
      tidy();
    },
    zoom,
    expect: (id, source, at) => {
      expected.current = id;
      // The layout does not know what was moved by hand. A new card follows its input there afterwards.
      const [laid, now] = [positions?.[source ?? ""], movedNow()[source ?? ""]];
      const [x, y] = laid && now ? [now.x - laid.x, now.y - laid.y] : [0, 0];
      hint.current = at ? { id, at: { x: at.x - x, y: at.y - y } } : null;
    },
    put: (id, at) => move({ [id]: { x: snap(at.x), y: snap(at.y) } }, true),
    picture: () => (placedNodes.length ? pictureOf(placedNodes, wires, vertical) : ""),
  }));

  const fitted = useRef("");
  const ready = positions !== null && nodes.length > 0;
  useEffect(() => {
    if (!ready || fitted.current === graphId) return;
    fitted.current = graphId;
    requestAnimationFrame(() => void flow.fitView({ ...FIT, duration: 0 }));
  }, [ready, graphId, flow]);

  // A tidied graph can be far from where its cards were dragged to, so it is brought back into view.
  const tidied = useRef(0);
  useEffect(() => {
    if (round <= tidied.current) return;
    tidied.current = round;
    requestAnimationFrame(() => void flow.fitView(FIT));
  }, [round, flow]);

  // The selection and the positions are the application's own. React Flow only reports what a click, a box or a
  // drag asked for.
  const change: OnNodesChange<AnyNode> = (changes) => {
    const drags = changes.getByType("position");
    if (movable && positions && drags.length) {
      const [now, next]: [Positions, Positions] = [movedNow(), {}];
      for (const { id, position } of drags) {
        const before = now[id] ?? positions[id];
        if (position && before && (position.x !== before.x || position.y !== before.y)) next[id] = position;
      }
      const dropped = drags.some((drag) => !drag.dragging);
      if (dropped || Object.keys(next).length) move(next, dropped);
    }
    const picks = changes.getByType("select");
    if (!picks.length) return;
    const next = new Set(selected);
    for (const { id, selected: on } of picks) {
      if (on) next.add(id);
      else next.delete(id);
    }
    const after = [...next];
    if (after.join() !== selected.join()) props.onSelect(after);
  };
  const start = (_: unknown, { nodeId, handleType }: OnConnectStartParams) =>
    setFrom(handleType === "source" ? nodeId : null);
  const portOf = (handle: string | null | undefined) => (!handle || handle === BODY || handle === IN ? null : handle);
  const end = (event: MouseEvent | TouchEvent, state: FinalConnectionState) => {
    setFrom(null);
    const { fromNode, toHandle, toNode } = state;
    const point = "changedTouches" in event ? event.changedTouches[0] : event;
    if (!point || !fromNode || state.fromHandle?.type !== "source" || state.isValid) return;
    const at = flow.screenToFlowPosition({ x: point.clientX, y: point.clientY }, { snapToGrid: false });
    const near = toHandle?.type === "target" ? toNode?.id : undefined;
    const over = boxAt(at, boxes)?.id ?? near;
    // Back on its own card, the wire is taken back.
    if (over === fromNode.id) return;
    if (over === undefined) {
      props.onConnectNew?.(fromNode.id, landing(at, state.from ?? at, vertical));
      return;
    }
    const problem = props.connectionProblem?.(fromNode.id, over, over === near ? portOf(toHandle?.id) : null);
    if (problem) props.onRefused?.(problem);
  };
  const connect = ({ source, target, targetHandle }: Connection) =>
    props.onConnect?.(source, target, portOf(targetHandle));

  return (
    <ReactFlow
      ref={view}
      data-canvas
      nodes={nodes}
      edges={wires}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      nodesDraggable={movable}
      nodeDragThreshold={4}
      snapToGrid
      snapGrid={SNAP}
      nodesConnectable={editable}
      deleteKeyCode={null}
      selectionKeyCode="Shift"
      multiSelectionKeyCode="Shift"
      selectionMode={SelectionMode.Partial}
      panOnScroll
      zoomOnDoubleClick={false}
      onlyRenderVisibleElements={cards.length > 80}
      minZoom={0.1}
      maxZoom={1.5}
      disableKeyboardA11y
      isValidConnection={({ source, target, targetHandle }) =>
        !props.connectionProblem?.(source, target, portOf(targetHandle))
      }
      onNodesChange={change}
      onNodeDoubleClick={(_, node) => node.type === "card" && props.onOpen?.(node.id)}
      onNodeContextMenu={(event, node) => {
        event.preventDefault();
        const at = { x: event.clientX, y: event.clientY };
        if (node.type === "card") props.onMenu?.(node.id, at);
        else if (node.type === "frame") props.onGroupMenu?.(node.data.label, at);
      }}
      onPaneContextMenu={(event) => {
        if (!props.onPaneMenu) return;
        event.preventDefault();
        const at = { x: event.clientX, y: event.clientY };
        const place = flow.screenToFlowPosition(at);
        props.onPaneMenu(at, place, boxNear(place, boxes)?.id);
      }}
      onEdgeClick={(_, edge) =>
        edge.id !== DRAFT &&
        edge.data &&
        editable &&
        edge.data.edge.side === "in" &&
        props.onEdgesDelete?.(edge.data.edge)
      }
      connectOnClick={false}
      connectionDragThreshold={PRESS}
      connectionRadius={30}
      connectionLineComponent={Pull}
      onConnect={connect}
      onConnectStart={start}
      onConnectEnd={end}
      proOptions={{ hideAttribution: true }}
      className="bg-background"
    >
      <Background variant={BackgroundVariant.Lines} gap={40} color="var(--grid)" bgColor="var(--background)" />
      {hasMap && (
        <MiniMap
          pannable
          zoomable
          position="bottom-right"
          className="m-4! hidden overflow-hidden rounded-lg border shadow-sm @min-[57rem]:block"
          style={MAP}
          bgColor="var(--card)"
          maskColor="color-mix(in oklab, var(--muted) 70%, transparent)"
          nodeColor={(node: AnyNode) =>
            node.type === "card"
              ? (node.data.card.tint ?? nodeColor(node.data.card.type))
              : node.type === "note"
                ? `var(--note-${node.data.note.color})`
                : "transparent"
          }
          nodeStrokeColor={(node) => (node.type === "card" || node.type === "note" ? "var(--border)" : "transparent")}
          nodeStrokeWidth={6}
        />
      )}
      {status && (
        <Panel position="top-left" className="hidden @2xl:block">
          {status}
        </Panel>
      )}
      <Panel position="bottom-left" className="pointer-events-none right-0 space-y-2">
        {above && <Middle map={hasMap}>{above}</Middle>}
        <Middle
          map={hasMap}
          before={
            <div
              role="group"
              aria-label={t`Zoom`}
              className={cn(
                "flex w-fit gap-0.5 rounded-xl border bg-popover p-2 shadow-md",
                // Beside a toolbar, only on a canvas that has room for both.
                toolbar && "mr-3 hidden @min-[50rem]:flex",
              )}
            >
              <IconButton label={t`Zoom out`} onClick={() => zoom(-1)}>
                <ZoomOutIcon />
              </IconButton>
              <IconButton label={t`Fit the graph`} onClick={() => void flow.fitView(FIT)}>
                <MaximizeIcon />
              </IconButton>
              <IconButton label={t`Zoom in`} onClick={() => zoom(1)}>
                <ZoomInIcon />
              </IconButton>
            </div>
          }
        >
          {toolbar}
        </Middle>
      </Panel>
      {notice && <Panel position="top-center">{notice}</Panel>}
    </ReactFlow>
  );
}

/**
 * What stands in the middle at the bottom of the canvas. It moves aside and gets narrower before it covers what is
 * beside it: on the left `before`, and on the right the small map, which has its own place in the corner.
 */
const Middle = ({ before, map, children }: { before?: ReactNode; map: boolean; children: ReactNode }) => (
  <div className="grid grid-cols-[1fr_minmax(0,auto)_1fr] items-end">
    <div className="pointer-events-auto justify-self-start">{before}</div>
    <div className="pointer-events-auto min-w-0">{children}</div>
    {map && <div className="hidden @min-[57rem]:block" style={{ width: MAP.width + 16 }} />}
  </div>
);

export const FlowCanvas = (props: Props) => (
  <ReactFlowProvider>
    <div className="@container h-full w-full">
      <Canvas {...props} />
    </div>
  </ReactFlowProvider>
);
