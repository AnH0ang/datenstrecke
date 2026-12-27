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
import { MaximizeIcon, ZoomInIcon, ZoomOutIcon } from "lucide-react";
import {
  type ReactNode,
  type Ref,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { nodeColor } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import {
  type Direction,
  frameAround,
  GRID,
  type Layout,
  type LayoutGraph,
  layoutRun,
  type Positions,
  routeKey,
} from "@/shared/lib/layout";

import { BODY, handlesOf, IN, OUT, sizeOf } from "../model/geometry";
import { follow, useMoved } from "../model/moved";
import type { CanvasCard, CanvasEdge } from "../model/types";
import { Card, type CardNode } from "./Card";
import { Frame, type FrameNode } from "./Frame";
import { Wire, type WireEdge } from "./Wire";

const nodeTypes = { card: Card, frame: Frame };
const edgeTypes = { wire: Wire };

// Room for what floats on the canvas.
const FIT = { padding: { x: "24px", top: "56px", bottom: "80px" }, maxZoom: 1, duration: 200 } as const;
const SNAP: [number, number] = [GRID, GRID];

export type FlowCanvasHandle = { fit: (ids?: string[]) => void; tidy: () => void; zoom: (step: number) => void };

type Point = { x: number; y: number };
type Props = {
  cards: CanvasCard[];
  edges: CanvasEdge[];
  selected: string[];
  direction?: Direction;
  editable?: boolean;
  /** The canvas belongs to one graph. Another id fits the view again. */
  graphId: string;
  /** Where the browser keeps the cards that were moved by hand. Without it, cards stay where the layout puts them. */
  positionsKey?: string;
  toolbar?: ReactNode;
  /** Shown at the top left. */
  status?: ReactNode;
  notice?: ReactNode;
  minimap?: boolean;
  onSelect: (ids: string[]) => void;
  onOpen?: (id: string) => void;
  onMenu?: (id: string, at: Point) => void;
  onGroupToggle?: (group: string) => void;
  onGroupOpen?: (group: string) => void;
  /** A wire from a dataset was let go on a transform. `port` is null when it was not let go on a port. */
  onConnect?: (data: string, transform: string, port: string | null) => void;
  /** A wire from a dataset was let go on the empty canvas. */
  onConnectNew?: (data: string, at: Point) => void;
  onInsert?: (edge: CanvasEdge, at: Point) => void;
  onEdgesDelete?: (edge: CanvasEdge) => void;
  connectionProblem?: (source: string, target: string, port: string | null) => string | null;
  onRefused?: (reason: string) => void;
  ref?: Ref<FlowCanvasHandle>;
};

/** Positions and wires of a graph. Only structure triggers a layout, and an edit is seeded with what is on screen. */
function useLayout(graph: LayoutGraph, graphId: string) {
  type Found = { id: string; round: number } & Layout;
  const [state, setState] = useState<Found | null>(null);
  const [round, setRound] = useState(0);
  const structure = JSON.stringify([graph, round]);
  const last = useRef<Found | null>(null);
  useEffect(() => {
    let live = true;
    const same =
      last.current?.id === graphId && last.current.round === round && Object.keys(last.current.positions).length > 0;
    void layoutRun(graph, same ? last.current?.positions : undefined).then((found) => {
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
    selected,
    direction = "RIGHT",
    editable = false,
    graphId,
    toolbar,
    notice,
    status,
    minimap = true,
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
      nodes: cards.map((card) => ({
        id: card.id,
        size: sizeOf(card),
        group: card.group,
        ...handlesOf(card, vertical),
      })),
      edges: [
        ...new Map(
          edges.map((edge) => [
            `${edge.source}>${edge.target}:${edge.port}`,
            { source: edge.source, target: edge.target, ...ends(edge) },
          ]),
        ).values(),
      ],
    }),
    [cards, edges, direction, vertical, ends],
  );
  const layoutId = `${graphId}|${direction}`;
  const { positions, routes, round, tidy } = useLayout(graph, layoutId);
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
  const insert = useCallback((edge: CanvasEdge, at: Point) => latest.current.onInsert?.(edge, at), []);
  const groupsOpen = Boolean(props.onGroupOpen);

  // Apart from the positions, so that a drag renders no card but the one that moves.
  const datas = useMemo(() => {
    const carried = from === null ? null : (cards.find((card) => card.id === from)?.type ?? null);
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
        },
      ]),
    );
  }, [cards, editable, vertical, from]);

  const nodes = useMemo<(CardNode | FrameNode)[]>(() => {
    if (!positions) return [];
    const shown: CardNode[] = cards.flatMap((card) => {
      const [position, data] = [moved[card.id] ?? positions[card.id], datas.get(card.id)];
      if (!position || !data) return [];
      const size = sizeOf(card);
      return [
        { id: card.id, type: "card", position, ...size, measured: size, data, selected: selected.includes(card.id) },
      ];
    });
    // A frame is drawn around where its members are now, so it follows a member that is dragged.
    const members = new Map<string, CardNode[]>();
    for (const node of shown) {
      const group = node.data.card.group;
      if (group) members.set(group, [...(members.get(group) ?? []), node]);
    }
    const frames: FrameNode[] = [...members].map(([group, inside]) => {
      const { x, y, width, height } = frameAround(
        inside.map((node) => ({ ...node.position, ...sizeOf(node.data.card) })),
      );
      return {
        id: `frame:${group}`,
        type: "frame",
        position: { x, y },
        width,
        height,
        measured: { width, height },
        data: { label: group, onToggle: toggle, onOpen: groupsOpen ? open : undefined },
        selectable: false,
        draggable: false,
        focusable: false,
        zIndex: -1,
      };
    });
    return [...frames, ...shown.map((node) => ({ ...node, zIndex: 1 }))];
  }, [cards, datas, positions, moved, selected, toggle, open, groupsOpen]);

  const wires = useMemo<WireEdge[]>(() => {
    const dimmed = new Set(cards.filter((card) => card.dimmed).map((card) => card.id));
    const real = new Set(cards.filter((card) => card.look === undefined).map((card) => card.id));
    // The layout knows a way for a wire as long as both of its cards are where the layout put them.
    const still = (id: string) => {
      const [now, laid] = [moved[id], positions?.[id]];
      return !now || (now.x === laid?.x && now.y === laid.y);
    };
    return edges.map((edge) => ({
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
  }, [edges, cards, editable, insert, ends, routes, positions, moved, vertical]);

  const zoom = (step: number) => void (step > 0 ? flow.zoomIn({ duration: 150 }) : flow.zoomOut({ duration: 150 }));
  useImperativeHandle(ref, () => ({
    fit: (ids) => void flow.fitView(ids?.length ? { ...FIT, nodes: ids.map((id) => ({ id })) } : FIT),
    // Back to what the layout computes: what was moved by hand is forgotten.
    tidy: () => {
      clear();
      tidy();
    },
    zoom,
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
  const change: OnNodesChange<CardNode | FrameNode> = (changes) => {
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
    if (!state.fromNode || state.fromHandle?.type !== "source") return;
    if (state.toNode) {
      const problem = props.connectionProblem?.(state.fromNode.id, state.toNode.id, portOf(state.toHandle?.id));
      if (problem) props.onRefused?.(problem);
      return;
    }
    const point = "changedTouches" in event ? event.changedTouches[0] : event;
    if (point) props.onConnectNew?.(state.fromNode.id, { x: point.clientX, y: point.clientY });
  };
  const connect = ({ source, target, targetHandle }: Connection) =>
    props.onConnect?.(source, target, portOf(targetHandle));

  return (
    <ReactFlow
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
        if (node.type === "card") props.onMenu?.(node.id, { x: event.clientX, y: event.clientY });
      }}
      onEdgeClick={(_, edge) =>
        edge.data && editable && edge.data.edge.side === "in" && props.onEdgesDelete?.(edge.data.edge)
      }
      onConnect={connect}
      onConnectStart={start}
      onConnectEnd={end}
      proOptions={{ hideAttribution: true }}
      className="bg-background"
    >
      <Background variant={BackgroundVariant.Lines} gap={40} color="var(--grid)" bgColor="var(--background)" />
      {minimap && cards.length > 8 && (
        <MiniMap
          pannable
          zoomable
          position="bottom-right"
          className="m-4! hidden overflow-hidden rounded-lg border shadow-sm @min-[880px]:block"
          style={{ width: 160, height: 100 }}
          bgColor="var(--card)"
          maskColor="color-mix(in oklab, var(--muted) 70%, transparent)"
          nodeColor={(node: CardNode | FrameNode) =>
            node.type === "card" ? (node.data.card.tint ?? nodeColor(node.data.card.type)) : "transparent"
          }
          nodeStrokeColor={(node) => (node.type === "card" ? "var(--border)" : "transparent")}
          nodeStrokeWidth={6}
        />
      )}
      {status && (
        <Panel position="top-left" className="hidden @2xl:block">
          {status}
        </Panel>
      )}
      {/* Only where it fits beside the toolbar. */}
      <Panel position="bottom-left" className={toolbar ? "hidden @min-[50rem]:block" : ""}>
        <div className="flex gap-0.5 rounded-xl border bg-popover p-2 shadow-md">
          <IconButton label="Zoom out" onClick={() => zoom(-1)}>
            <ZoomOutIcon />
          </IconButton>
          <IconButton label="Fit the graph" onClick={() => void flow.fitView(FIT)}>
            <MaximizeIcon />
          </IconButton>
          <IconButton label="Zoom in" onClick={() => zoom(1)}>
            <ZoomInIcon />
          </IconButton>
        </div>
      </Panel>
      {notice && <Panel position="top-center">{notice}</Panel>}
      {toolbar && <Panel position="bottom-center">{toolbar}</Panel>}
    </ReactFlow>
  );
}

export const FlowCanvas = (props: Props) => (
  <ReactFlowProvider>
    <div className="@container h-full w-full">
      <Canvas {...props} />
    </div>
  </ReactFlowProvider>
);
