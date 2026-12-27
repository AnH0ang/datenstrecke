/** The canvas as a picture. It is drawn anew as plain SVG, because a copy of the page would need its styles and fonts. */
import { getSmoothStepPath, Position } from "@xyflow/react";
import { LayersIcon, PowerOffIcon } from "lucide-react";
import type { ReactNode } from "react";

import { nodeColor, NodeIcon } from "@/entities/flow";
import { xmlOf } from "@/shared/lib/markup";
import type { Point } from "@/shared/lib/layout";

import { handlesOf, hasRows, HEAD, LINE, noteLines, ROW, rowsOf, sizeOf } from "../model/geometry";
import { wirePath } from "../model/route";
import type { CanvasCard, CanvasPort } from "../model/types";
import type { AnyNode } from "./nodes";
import type { WireEdge } from "./Wire";

const MONO = "'Geist Mono Variable', ui-monospace, Menlo, Consolas, monospace";
const SANS = "'DM Sans Variable', ui-sans-serif, system-ui, sans-serif";
const MARGIN = 32;
const TONES = {
  success: "var(--success)",
  warning: "var(--warning)",
  info: "var(--info)",
  destructive: "var(--destructive)",
  neutral: "var(--card)",
};

/** A picture has no dots for a text that is too long, so it is cut here. */
const cut = (text: string, most: number) => (text.length > most ? `${text.slice(0, most - 1)}…` : text);

type LineProps = {
  x: number;
  y: number;
  text: string;
  most: number;
  mono?: boolean;
  bold?: boolean;
  size?: number;
  color?: string;
  end?: boolean;
};

const Line = ({
  x,
  y,
  text,
  most,
  mono = false,
  bold = false,
  size = 12,
  color = "var(--foreground)",
  end,
}: LineProps) => (
  <text
    {...{ x, y, fill: color, fontSize: size, fontFamily: mono ? MONO : SANS, fontWeight: bold ? 700 : 500 }}
    textAnchor={end ? "end" : "start"}
  >
    {cut(text, most)}
  </text>
);

const Icon = ({ x, y, size, children }: { x: number; y: number; size: number; children: ReactNode }) => (
  <g transform={`translate(${x} ${y}) scale(${size / 24})`} style={{ color: "var(--ink)" }}>
    {children}
  </g>
);

/** The mark of a port: rows are round, a model is a diamond, metrics are a square. */
function Port({ at, kind, open }: { at: Point; kind: string | null | undefined; open: boolean }) {
  const line = {
    fill: open ? "var(--card)" : nodeColor(kind ?? "table"),
    stroke: open ? "var(--destructive)" : "var(--border)",
    strokeWidth: 2,
  };
  if (kind !== "model" && kind !== "evaluation") return <circle cx={at.x} cy={at.y} r={5} {...line} />;
  const turn = kind === "model" ? `rotate(45 ${at.x} ${at.y})` : undefined;
  return <rect x={at.x - 5} y={at.y - 5} width={10} height={10} rx={2} transform={turn} {...line} />;
}

function DataPicture({ card }: { card: CanvasCard }) {
  const { width, height } = sizeOf(card);
  const dashed = card.look === "stub" || card.hollow;
  return (
    <>
      {!dashed && <rect x={3} y={3} width={width} height={height} rx={5} fill="var(--border)" />}
      <rect {...{ width, height, rx: 5 }} fill="var(--card)" />
      <path d={`M0 28V5a5 5 0 0 1 5-5H${width - 5}a5 5 0 0 1 5 5V28Z`} fill={card.tint ?? nodeColor(card.type)} />
      <line x1={0} y1={28} x2={width} y2={28} stroke="var(--border)" strokeWidth={2} />
      <rect
        {...{ width, height, rx: 5 }}
        fill="none"
        stroke="var(--border)"
        strokeWidth={2}
        strokeDasharray={dashed ? "5 4" : undefined}
      />
      <Icon x={9} y={6} size={16}>
        {card.look === "box" ? <LayersIcon /> : <NodeIcon type={card.type} className="" />}
      </Icon>
      <Line
        x={32}
        y={19}
        text={card.title}
        most={Math.floor((width - 60) / 7.8)}
        size={13}
        color="var(--ink)"
        mono
        bold
      />
      <circle
        cx={width - 15}
        cy={14}
        r={5}
        fill={TONES[card.error ? "destructive" : card.tone]}
        stroke="var(--ink)"
        strokeWidth={2}
      />
      <Line x={11} y={46} text={card.detail} most={28} color="var(--muted-foreground)" />
      {card.look !== "stub" && (
        <Line
          x={11}
          y={64}
          text={card.error ?? card.state}
          most={card.checks ? 18 : 28}
          color="var(--muted-foreground)"
        />
      )}
      {card.checks && (
        <Line x={width - 11} y={64} text={card.checks.label} most={10} color="var(--muted-foreground)" end />
      )}
    </>
  );
}

function TransformPicture({ card }: { card: CanvasCard }) {
  const { width, height } = sizeOf(card);
  const rows = hasRows(card);
  const middle = rows ? HEAD / 2 : height / 2;
  const port = (item: CanvasPort | undefined, index: number, end: boolean) =>
    item && (
      <Line
        key={`${end}${index}`}
        x={end ? width - 14 : 14}
        y={HEAD + index * ROW + 14}
        text={item.port}
        most={11}
        size={11}
        color={!item.wired && item.required ? "var(--destructive-ink)" : "var(--muted-foreground)"}
        mono
        end={end}
      />
    );
  return (
    <>
      <rect
        {...{ width, height, rx: 20 }}
        fill="var(--secondary-background)"
        stroke="var(--border)"
        strokeWidth={2}
        strokeDasharray={card.disabled || card.look ? "5 4" : undefined}
      />
      <circle cx={22} cy={middle} r={10} fill={card.tint ?? "var(--muted)"} stroke="var(--border)" strokeWidth={2} />
      <Icon x={16} y={middle - 6} size={12}>
        {card.disabled ? <PowerOffIcon /> : <NodeIcon type={card.type} className="" />}
      </Icon>
      <Line x={38} y={middle - 2} text={card.title} most={17} mono bold />
      <Line
        x={38}
        y={middle + 12}
        text={card.error ?? (card.disabled ? card.state : card.detail)}
        most={22}
        size={11}
        color="var(--muted-foreground)"
      />
      <circle
        cx={width - 15}
        cy={middle}
        r={5}
        fill={TONES[card.error ? "destructive" : card.tone]}
        stroke="var(--border)"
        strokeWidth={2}
      />
      {rows &&
        Array.from({ length: rowsOf(card) }, (_, index) => [
          port(card.inputs?.[index], index, false),
          port(card.outputs?.[index], index, true),
        ])}
    </>
  );
}

/** Where the ports of a card are on the canvas, by their name. */
function portsOf(card: CanvasCard, { x, y }: Point, vertical: boolean) {
  const { width, height } = sizeOf(card);
  const handles = handlesOf(card, vertical);
  const near = (at: number) => (vertical ? { x: x + at, y } : { x, y: y + at });
  const far = (at: number) => (vertical ? { x: x + at, y: y + height } : { x: x + width, y: y + at });
  return {
    inputs: new Map(handles.inputs.map((port) => [port.id, near(port.at)])),
    outputs: new Map(handles.outputs.map((port) => [port.id, far(port.at)])),
  };
}

type Drawn = { nodes: AnyNode[]; wires: WireEdge[]; vertical: boolean };

function Picture({ nodes, wires, vertical }: Drawn) {
  const box = {
    left: Math.min(...nodes.map((node) => node.position.x)) - MARGIN,
    top: Math.min(...nodes.map((node) => node.position.y)) - MARGIN,
    right: Math.max(...nodes.map((node) => node.position.x + (node.width ?? 0))) + MARGIN,
    bottom: Math.max(...nodes.map((node) => node.position.y + (node.height ?? 0))) + MARGIN,
  };
  const [width, height] = [box.right - box.left, box.bottom - box.top];
  const cards = nodes.filter((node) => node.type === "card");
  const ports = new Map(cards.map((node) => [node.id, portsOf(node.data.card, node.position, vertical)]));
  // What is selected or searched for matters only to the person at the canvas. What is disabled matters to all.
  const off = new Set(cards.filter((node) => node.data.card.disabled).map((node) => node.id));
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      {...{ width, height }}
      viewBox={`${box.left} ${box.top} ${width} ${height}`}
    >
      <rect x={box.left} y={box.top} {...{ width, height }} fill="var(--background)" />
      {nodes.map(
        (node) =>
          node.type === "frame" && (
            <g key={node.id} transform={`translate(${node.position.x} ${node.position.y})`}>
              <rect
                {...{ width: node.width, height: node.height, rx: 5 }}
                fill="var(--secondary)"
                fillOpacity={0.6}
                stroke="var(--border)"
                strokeWidth={2}
                strokeDasharray="5 4"
              />
              <Line x={14} y={23} text={node.data.label} most={60} mono bold />
            </g>
          ),
      )}
      {wires.map((wire) => {
        const source = ports.get(wire.source)?.outputs.get(wire.sourceHandle ?? "");
        const target = ports.get(wire.target)?.inputs.get(wire.targetHandle ?? "");
        if (!source || !target) return null;
        const [sourcePosition, targetPosition] = vertical
          ? [Position.Bottom, Position.Top]
          : [Position.Right, Position.Left];
        const [path] =
          wirePath(source, target, wire.data?.route, vertical) ??
          getSmoothStepPath({
            sourceX: source.x,
            sourceY: source.y,
            targetX: target.x,
            targetY: target.y,
            sourcePosition,
            targetPosition,
            borderRadius: 10,
          });
        const dash = wire.data?.edge.kind === "model" ? "6 4" : undefined;
        const line = { stroke: "var(--wire)", strokeWidth: 2, strokeDasharray: dash };
        return (
          <path
            key={wire.id}
            d={path}
            fill="none"
            {...line}
            opacity={off.has(wire.source) || off.has(wire.target) ? 0.35 : 1}
          />
        );
      })}
      {cards.map(({ id, position, data: { card } }) => {
        const plain = card.role === "dataset" || card.look !== undefined;
        const kinds = new Map([...(card.inputs ?? []), ...(card.outputs ?? [])].map((port) => [port.port, port]));
        const at = ports.get(id);
        const marks = [
          // A dataset that nothing writes has nothing on its near side.
          ...(plain && !card.written && card.look === undefined ? [] : (at?.inputs ?? [])),
          ...(at?.outputs ?? []),
        ];
        return (
          <g key={id}>
            <g transform={`translate(${position.x} ${position.y})`}>
              {plain ? <DataPicture card={card} /> : <TransformPicture card={card} />}
            </g>
            {marks.map(([name, point]) => (
              <Port
                key={`${name}${point.x}${point.y}`}
                at={point}
                kind={plain ? card.type : kinds.get(name)?.kind}
                open={!plain && Boolean(kinds.get(name)?.required && !kinds.get(name)?.wired)}
              />
            ))}
          </g>
        );
      })}
      {nodes.map(
        (node) =>
          node.type === "note" && (
            <g key={node.id} transform={`translate(${node.position.x} ${node.position.y})`}>
              <rect
                {...{ width: node.width, height: node.height }}
                fill={`var(--note-${node.data.note.color})`}
                stroke="var(--border)"
                strokeWidth={2}
              />
              {noteLines(node.data.note.text)
                .slice(0, (node.height ?? 0) / LINE - 1)
                .map((line, index) => (
                  <Line key={index} x={13} y={24 + index * LINE} text={line} most={40} size={13} color="var(--ink)" />
                ))}
            </g>
          ),
      )}
    </svg>
  );
}

/** An SVG file with everything that is on the canvas. It brings along the colours of the page. */
export function pictureOf(nodes: AnyNode[], wires: WireEdge[], vertical: boolean): string {
  const text = xmlOf(
    <Picture nodes={nodes.filter((node) => node.type !== "draft")} wires={wires} vertical={vertical} />,
  );
  const page = getComputedStyle(document.documentElement);
  const names = new Set([...text.matchAll(/var\((--[\w-]+)/g)].map((match) => match[1]!));
  const colours = [...names].map((name) => `${name}:${page.getPropertyValue(name).trim()}`).join(";");
  return text.replace("<svg ", `<svg style="${colours}" `);
}
