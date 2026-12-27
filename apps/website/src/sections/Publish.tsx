import { Heading } from "../components/Heading";
import { Shot } from "../components/Shot";
import narrow from "../images/changes-narrow.png";
import changes from "../images/changes.png";

export function Publish() {
  return (
    <section id="publish" className="wrap py-section">
      <Heading title="See what a change does to production before you publish it">
        Every branch has an environment of its own. Before you merge it, the Studio shows the diff, checks it against
        the settings of production, runs your flow tests, and lists what the next production build will do.
      </Heading>
      <Shot
        src={changes}
        width={2400}
        height={1720}
        narrow={{ src: narrow, width: 960, height: 1700 }}
        alt="The page for publishing the branch first-steps: one changed line in flows/features.yaml, the passed checks, and the plan for prod, which builds one dataset, takes one from the branch and leaves six as they are."
      />
    </section>
  );
}
