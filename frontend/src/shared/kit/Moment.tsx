import { ago, moment } from "@/shared/lib/format";

import { Hint } from "./Hint";

export const Ago = ({ at, className }: { at: string | null | undefined; className?: string }) =>
  at ? (
    <Hint text={moment(at)}>
      <time dateTime={at} className={className}>
        {ago(at)}
      </time>
    </Hint>
  ) : (
    <span className={className}>–</span>
  );
