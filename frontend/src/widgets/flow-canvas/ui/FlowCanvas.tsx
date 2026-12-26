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
  useMemo,
  useRef,
  useState,
} from "react";

import { nodeColor } from "@/entities/flow";
import { IconButton } from "@/shared/kit";
import { type Direction, type Layout, type LayoutGraph, layoutRun } from "@/shared/lib/layout";

import type { CanvasCard, CanvasEdge } from "../model/types";
import { Card, type CardNode } from "./Card";
import { Frame, type FrameNode } from "./Frame";
import { Wire, type WireEdge } from "./Wire";

const nodeTypes = { card: Card, frame: Frame };
const edgeTypes = { wire: Wire };

/** One size per kind of card, known before it renders, so the layout runs before the first paint. */
const SIZES = { card: { width: 240, height: 76 }, stub: { width: 220, height: 52 }, box: { width: 240, height: 76 } };
const sizeOf = (card: CanvasCard) => SIZES[card.look ?? "card"];
// Room for what floats on the canvas.
const FIT = { padding: { x: "24px", top: "56px", bottom: "80px" }, maxZoom: 1, duration: 200 } as const;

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
  onConnect?: (reference: string, target: string) => void;
  onConnectNew?: (reference: string, at: Point) => void;
  onInsert?: (edge: CanvasEdge, at: Point) => void;
  onEdgesDelete?: (edge: CanvasEdge) => void;
  connectionProblem?: (source: string, target: string) => string | null;
  onRefused?: (reason: string) => void;
  onDragTried?: () => void;
  ref?: Ref<FlowCanvasHandle>;
};

/** Positions of a graph. Only structure triggers a layout, and an edit is seeded with what is on screen. */
function useLayout(graph: LayoutGraph, graphId: string) {
  const [state, setState] = useState<{ id: string; key: string; layout: Layout } | null>(null);
  const [round, setRound] = useState(0);
  const structure = JSON.stringify([graph, round]);
  const last = useRef<{ id: string; round: number; layout: Layout } | null>(null);
  useEffect(() => {
    let live = true;
    const same =
      last.current?.id === graphId &&
      last.current.round === round &&
      Object.keys(last.current.layout.positions).length > 0;
    void layoutRun(graph, same ? last.current?.layout.positions : undefined).then((layout) => {
      if (!live) return;
      last.current = { id: graphId, round, layout };
      setState({ id: graphId, key: structure, layout });
    });
    return () => {
      live = false;
    };
    // `structure` holds the whole graph.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [structure, graphId]);
  return { layout: state?.id === graphId ? state.layout : null, tidy: () => setRound((before) => before + 1) };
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

  const graph = useMemo<LayoutGraph>(
    () => ({
      direction,
      nodes: cards.map((card) => ({ id: card.id, size: sizeOf(card), group: card.group })),
      edges: [
        ...new Map(
          edges.map((edge) => [`${edge.source}>${edge.target}`, { source: edge.source, target: edge.target }]),
        ).values(),
      ],
    }),
    [cards, edges, direction],
  );
  const { layout, tidy } = useLayout(graph, `${graphId}|${direction}`);

  const toggle = useCallback((group: string) => latest.current.onGroupToggle?.(group), []);
  const open = useCallback((group: string) => latest.current.onGroupOpen?.(group), []);
  const insert = useCallback((edge: CanvasEdge, at: Point) => latest.current.onInsert?.(edge, at), []);
  const groupsOpen = Boolean(props.onGroupOpen);

  const nodes = useMemo<(CardNode | FrameNode)[]>(() => {
    if (!layout) return [];
    const frames: FrameNode[] = Object.entries(layout.frames)
      .filter(([group]) => cards.some((card) => card.group === group))
      .map(([group, { x, y, width, height }]) => ({
        id: `frame:${group}`,
        type: "frame",
        position: { x, y },
        width,
        height,
        measured: { width, height },
        data: { label: group, onToggle: toggle, onOpen: groupsOpen ? open : undefined },
        selectable: false,
        focusable: false,
        zIndex: -1,
      }));
    const shown: CardNode[] = cards
      .filter((card) => layout.positions[card.id])
      .map((card) => ({
        id: card.id,
        type: "card",
        position: layout.positions[card.id] ?? { x: 0, y: 0 },
        ...sizeOf(card),
        measured: sizeOf(card),
        data: {
          card,
          connectable: editable && card.look === undefined,
          vertical: direction === "DOWN",
          refused: from !== null && from !== card.id && Boolean(latest.current.connectionProblem?.(from, card.id)),
        },
        selected: selected.includes(card.id),
        zIndex: 1,
      }));
    return [...frames, ...shown];
  }, [cards, layout, selected, editable, direction, from, toggle, open, groupsOpen]);

  const wires = useMemo<WireEdge[]>(() => {
    const dimmed = new Set(cards.filter((card) => card.dimmed).map((card) => card.id));
    const real = new Set(cards.filter((card) => card.look === undefined).map((card) => card.id));
    return edges.map((edge) => ({
      id: `${edge.source}.${edge.output}>${edge.target}:${edge.local}`,
      type: "wire",
      source: edge.source,
      sourceHandle: edge.output || null,
      target: edge.target,
      data: {
        edge,
        dimmed: dimmed.has(edge.source) || dimmed.has(edge.target),
        onInsert: editable && real.has(edge.source) && real.has(edge.target) ? insert : undefined,
      },
    }));
  }, [edges, cards, editable, insert]);

  const zoom = (step: number) => void (step > 0 ? flow.zoomIn({ duration: 150 }) : flow.zoomOut({ duration: 150 }));
  useImperativeHandle(ref, () => ({
    fit: (ids) => void flow.fitView(ids?.length ? { ...FIT, nodes: ids.map((id) => ({ id })) } : FIT),
    tidy,
    zoom,
  }));

  const fitted = useRef("");
  const ready = layout !== null && nodes.length > 0;
  useEffect(() => {
    if (!ready || fitted.current === graphId) return;
    fitted.current = graphId;
    requestAnimationFrame(() => void flow.fitView({ ...FIT, duration: 0 }));
  }, [ready, graphId, flow]);

  // The selection is the application's own. React Flow only reports what a click or a box asked for.
  const change: OnNodesChange<CardNode | FrameNode> = (changes) => {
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
  const end = (event: MouseEvent | TouchEvent, state: FinalConnectionState) => {
    setFrom(null);
    if (!state.fromNode || state.fromHandle?.type !== "source") return;
    const output = state.fromHandle.id;
    const reference = output ? `${state.fromNode.id}.${output}` : state.fromNode.id;
    if (state.toNode) {
      const problem = props.connectionProblem?.(state.fromNode.id, state.toNode.id);
      if (problem) props.onRefused?.(problem);
      return;
    }
    const point = "changedTouches" in event ? event.changedTouches[0] : event;
    if (point) props.onConnectNew?.(reference, { x: point.clientX, y: point.clientY });
  };
  const connect = ({ source, sourceHandle, target }: Connection) =>
    props.onConnect?.(sourceHandle ? `${source}.${sourceHandle}` : source, target);

  return (
    <ReactFlow
      data-canvas
      nodes={nodes}
      edges={wires}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      nodesDraggable={false}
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
      isValidConnection={({ source, target }) => !props.connectionProblem?.(source, target)}
      onNodesChange={change}
      onNodeDoubleClick={(_, node) => node.type === "card" && props.onOpen?.(node.id)}
      onNodeContextMenu={(event, node) => {
        event.preventDefault();
        if (node.type === "card") props.onMenu?.(node.id, { x: event.clientX, y: event.clientY });
      }}
      onNodeDrag={() => props.onDragTried?.()}
      onEdgeClick={(_, edge) => edge.data && editable && props.onEdgesDelete?.(edge.data.edge)}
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
      <Panel position="bottom-left" className={toolbar ? "hidden @2xl:block" : ""}>
        <div className="flex gap-0.5 rounded-lg border bg-popover p-1 shadow-xs">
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
