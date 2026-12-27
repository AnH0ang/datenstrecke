import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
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
    <Card className="relative my-5 gap-0 bg-secondary-background py-0 shadow-xl">
      <div className="absolute top-3 right-3">
        <Button size="sm" variant="secondary" onClick={() => void copy()}>
          {label}
        </Button>
      </div>
      {/* The keyboard can scroll what is too long for a phone. */}
      <pre tabIndex={0} className="overflow-x-auto px-5 pt-14 pb-5 font-mono text-sm/[1.8]">
        <code>{commands}</code>
      </pre>
    </Card>
  );
}
