import { useState } from "react";

/** Commands to run, with a button that copies them. */
export function Terminal({ commands }: { commands: string }) {
  const [label, setLabel] = useState("Copy");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(commands);
      setLabel("Copied");
    } catch {
      setLabel("Select and copy");
    }
    setTimeout(() => setLabel("Copy"), 2000);
  };
  return (
    <div className="relative my-5 rounded-md border bg-secondary-background shadow-xl">
      <button
        type="button"
        onClick={() => void copy()}
        className="absolute top-3 right-3 rounded-md border bg-card px-3 py-1 text-sm font-[650] hover:bg-main hover:text-main-foreground"
      >
        {label}
      </button>
      {/* The keyboard can scroll what is too long for a phone. */}
      <pre tabIndex={0} className="overflow-x-auto px-5 pt-14 pb-5 font-mono text-sm/[1.8]">
        <code>{commands}</code>
      </pre>
    </div>
  );
}
