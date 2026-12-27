import type { Row } from "../plans";
import { FILLS } from "./Flow";

const CELL = "px-2 py-2 text-left sm:px-3.5";

export function PlanTable({ plan }: { plan: Row[] }) {
  return (
    <table className="mt-4 w-full border-separate border-spacing-0 rounded-md border bg-card text-xs/[1.35] shadow-md sm:text-sm/[1.35]">
      <thead className="bg-secondary font-bold">
        <tr>
          {["Step", "Action", "Reason"].map((name) => (
            <th key={name} scope="col" className={`${CELL} border-b`}>
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="[&>tr+tr>*]:border-t-1 [&>tr+tr>*]:border-t-border/20">
        {plan.map(({ step, action, reason }) => (
          <tr key={step}>
            <th scope="row" className={`${CELL} font-mono font-semibold`}>
              {step}
            </th>
            <td className={CELL}>
              <span
                className={`inline-block rounded-sm border-[1.5px] px-2 py-px text-center font-[650] sm:min-w-15 ${FILLS[action]}`}
              >
                {action}
              </span>
            </td>
            <td className={CELL}>{reason}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
