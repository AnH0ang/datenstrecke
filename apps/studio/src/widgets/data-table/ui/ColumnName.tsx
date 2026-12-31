import { Fragment } from "react";

/** The whole name of a column. A long one goes on in the next line, behind an underscore where it has one. */
export const ColumnName = ({ name }: { name: string }) => (
  <span className="block w-max max-w-66 wrap-break-word whitespace-normal">
    {name.split(/(?<=[_.\-/])/).map((part, index) => (
      <Fragment key={index}>
        {part}
        <wbr />
      </Fragment>
    ))}
  </span>
);
