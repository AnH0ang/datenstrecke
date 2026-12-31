import plan from "@images/changes.png?w=2680&format=webp";
import planDark from "@images/changes-dark.png?w=2680&format=webp";

import { PageLink } from "./PageLink";
import { Screenshot } from "./Screenshot";

/** What a picture of a page alone does not tell: how a build decides what to do. */
export function Builds() {
  return (
    <section className="border-y bg-secondary">
      <div className="wrap grid grid-cols-1 items-center gap-12 py-24 sm:py-28 lg:grid-cols-[minmax(0,1fr)_26rem] lg:gap-20">
        <div>
          <h2 className="title max-w-[18ch]">Change one step, and only what follows is built again</h2>
          <p className="mt-6 max-w-[58ch] text-lg leading-relaxed text-pretty">
            Every result is kept with a fingerprint of all that it was made from. A build compares the fingerprints and
            skips the rest. Branches work the same way: a new one sees the data of production at once, and stores only
            what you change on it.
          </p>
          <p className="mt-6 text-lg">
            <PageLink page="concepts/snapshots">How a build decides</PageLink>
          </p>
        </div>
        <figure>
          <Screenshot
            picture={{ light: plan, dark: planDark }}
            alt="The plan for production after one changed line: it builds one dataset, has one already, leaves six as they are, and keeps the model."
            crop={{ left: 0.7335, top: 0.4635, width: 0.2435 }}
            className="aspect-653/860 shadow-lg"
          />
          <figcaption className="mt-5 text-muted-foreground">
            The plan for production after one changed line: one dataset is built, and six stay as they are.
          </figcaption>
        </figure>
      </div>
    </section>
  );
}
