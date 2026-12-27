import { ButtonLink } from "../components/ButtonLink";
import { Shot } from "../components/Shot";
import narrow from "../images/flow-narrow.png";
import flow from "../images/flow.png";
import { docs } from "../links";

export function Hero() {
  return (
    <section className="wrap pt-[clamp(3rem,7vw,6rem)] pb-section">
      <h1 className="max-w-[14em] text-display font-[780] text-balance">
        Build pipelines and models on&nbsp;a&nbsp;canvas. Keep them in&nbsp;git.
      </h1>
      <p className="mt-7 max-w-[36em] text-[clamp(1.125rem,1.6vw,1.3125rem)]/[1.5] text-pretty">
        datenstrecke turns files and tables into features, models and scores. Draw the flow in the browser, or write it
        in YAML and Python. Either way you edit the same files, on a laptop or on your own server.
      </p>
      <p className="mt-9 flex flex-wrap gap-4">
        <ButtonLink large href={docs("quickstart")}>
          Get started
        </ButtonLink>
        <ButtonLink large variant="outline" href={docs("quickstart-cli")}>
          Try it without a server
        </ButtonLink>
      </p>
      <Shot
        src={flow}
        width={2880}
        height={1320}
        narrow={{ src: narrow, width: 960, height: 1488 }}
        fetchPriority="high"
        frame="mt-[clamp(2.5rem,5vw,4.5rem)]"
        alt="The Studio with the flow of the churn example. Customers are split into a training and a test table, a model learns from the first, is evaluated on the second, and scores every customer."
      />
    </section>
  );
}
