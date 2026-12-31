import welcome from "@images/welcome.png?w=2000&format=webp";
import welcomeDark from "@images/welcome-dark.png?w=2000&format=webp";
import { Button } from "@datenstrecke/ui/components/button";

import { DEMO } from "@/shared/config";

import { Screenshot } from "./Screenshot";

/** The last word of the page: the way to try the product that asks for the least. */
export function Demo() {
  return (
    <section className="border-t on-main">
      <div className="wrap grid grid-cols-1 items-center gap-12 py-20 sm:py-24 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-16">
        <div>
          <h2 className="title">Try it before you install anything</h2>
          <p className="mt-5 max-w-[46ch] text-lg leading-relaxed text-pretty">
            The demo runs in your browser. Sign up, and open a project that comes with data, a model and a report.
          </p>
          <Button asChild size="lg" variant="outline" className="mt-8">
            <a href={DEMO}>Try the demo</a>
          </Button>
        </div>
        <Screenshot
          picture={{ light: welcome, dark: welcomeDark }}
          alt="The page that a new account sees: it can explore the demo project, use its own data, or bring a repository."
          crop={{ left: 0.2015, top: 0, width: 0.7985 }}
          className="aspect-8/5 shadow-lg"
        />
      </div>
    </section>
  );
}
