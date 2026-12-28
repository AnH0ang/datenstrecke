import { figure } from "@/shared/lib/format";

/** One number, large enough to be read from afar. */
export const NumberCard = ({ value }: { value: number | null }) => (
  <p className="text-4xl font-extrabold tracking-tight">{value === null ? "–" : figure(value)}</p>
);
