import { type ReactNode, useId } from "react";

type Props = {
  title: string;
  description?: ReactNode;
  /** Puts the control beside the title instead of below it, for one that is a single line. */
  beside?: boolean;
  /** The control. It takes its name from the title. */
  children: (label: { "aria-labelledby": string }) => ReactNode;
};

export function Setting({ title, description, beside = false, children }: Props) {
  const id = useId();
  return (
    <div className={beside ? "flex flex-wrap items-center justify-between gap-x-6 gap-y-3" : "space-y-3"}>
      <div className="space-y-1">
        <h3 id={id} className="text-sm font-bold">
          {title}
        </h3>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children({ "aria-labelledby": id })}
    </div>
  );
}
