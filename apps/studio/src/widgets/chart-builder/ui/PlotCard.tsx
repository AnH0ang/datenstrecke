/** What a chart says about the place below the pointer. A line can carry the color of its series. */
export const PlotCard = ({ title, lines }: { title?: string; lines: [string, string, string?][] }) => (
  <div className="grid min-w-32 gap-1 rounded-lg border border-border bg-secondary-background px-2.5 py-1.5 text-xs shadow-xs">
    {title && <div className="font-medium">{title}</div>}
    {lines.map(([name, value, color]) => (
      <div key={name} className="flex items-center gap-2">
        {color && <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: color }} />}
        <span className="mr-auto pr-2 text-muted-foreground">{name}</span>
        <span className="font-mono font-medium tabular-nums">{value}</span>
      </div>
    ))}
  </div>
);
