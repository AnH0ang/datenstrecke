type Props = {
  code: string;
  /** The words that make up the structure. */
  strong: RegExp;
  /** The first and the last line that stand out, counted from one. */
  marked: [number, number];
};

/** Lines of code, with a few words and lines picked out. */
export function Code({ code, strong, marked: [first, last] }: Props) {
  return (
    <pre className="w-max min-w-full py-4.5 font-mono text-xs/[1.8]">
      <code>
        {code
          .trim()
          .split("\n")
          .map((line, index) => (
            <span
              // The lines never change their order.
              // eslint-disable-next-line react/no-array-index-key
              key={index}
              className={`block min-h-lh px-5 ${index + 1 >= first && index + 1 <= last ? "bg-accent" : ""}`}
            >
              {line.split(strong).map((part, at) =>
                at % 2 ? (
                  // eslint-disable-next-line react/no-array-index-key
                  <b key={at} className="font-semibold text-info-ink">
                    {part}
                  </b>
                ) : (
                  part
                ),
              )}
              {"\n"}
            </span>
          ))}
      </code>
    </pre>
  );
}
