import flow from "@images/flow-canvas.png?w=2400&format=webp";
import flowDark from "@images/flow-canvas-dark.png?w=2400&format=webp";
import { Button } from "@datenstrecke/ui/components/button";
import { Link } from "@tanstack/react-router";

import { DEMO } from "@/shared/config";

import { Screenshot } from "./Screenshot";

export function Hero() {
  return (
    <section className="border-b paper [--grid:color-mix(in_oklab,var(--main)_18%,transparent)]">
      <div className="wrap pt-14 sm:pt-20">
        <h1 className="text-5xl leading-[1.04] font-extrabold tracking-[-0.035em] text-balance lg:text-[3.75rem] xl:text-[4rem]">
          <span className="block">Build pipelines and models on a canvas.</span>{" "}
          <span className="block">Keep them in git.</span>
        </h1>
        <p className="mt-7 max-w-[58ch] text-lg leading-relaxed text-pretty sm:text-xl sm:leading-relaxed">
          datenstrecke turns raw tables into features, models and reports. Draw the flow in the browser, or write it in
          YAML and Python. Both edit the same files, and everything runs on your own machines.
        </p>
        <div className="mt-9 flex flex-wrap items-center gap-4">
          <Button asChild size="lg">
            <a href={DEMO}>Try the demo</a>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link to="/docs/$/" params={{ _splat: "quickstart" }}>
              Get started
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link to="/docs/$/" params={{ _splat: "" }}>
              Read the documentation
            </Link>
          </Button>
        </div>
        <p className="mt-6 text-muted-foreground">Open source, under the Apache License 2.0.</p>
        <Screenshot
          first
          picture={{ light: flow, dark: flowDark }}
          alt="The Studio with a flow on its canvas: tables in green, the steps between them in white, a model in pink. Beside it are the settings of the selected table."
          className="mt-12 aspect-4/3 rounded-b-none border-b-0 shadow-xl sm:aspect-2/1"
        />
      </div>
    </section>
  );
}
