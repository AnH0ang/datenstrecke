import { Heading } from "../components/Heading";
import { Panel } from "../components/Panel";
import { TextLink } from "../components/TextLink";
import approval from "../images/approval.png";
import checks from "../images/checks.png";
import steps from "../images/steps.png";
import triggers from "../images/triggers.png";
import { docs } from "../links";

const MORE = [
  { name: "Notebooks", page: "build/notebooks", text: "in marimo, on the same data" },
  { name: "Roles", page: "manage/members", text: "for production and for branches" },
  { name: "Audit log", page: "manage/audit-log", text: "of every change and preview" },
  { name: "Single sign-on", page: "self-hosting/sign-in", text: "with OpenID Connect" },
  { name: "Notifications", page: "operate/notifications", text: "when a run or a check fails" },
  { name: "Flow tests", page: "build/flow-tests", text: "with small fixtures" },
  { name: "HTTP API", page: "reference/http-api", text: "and service accounts" },
];

const CORNER = "top-5 left-5 sm:top-8 sm:left-8";

export function Operate() {
  return (
    <section id="operate" className="wrap py-section">
      <Heading title="Bad data stops here, and good data arrives on time" />
      <div className="grid gap-x-8 gap-y-12 lg:grid-cols-12">
        <Panel
          className="lg:col-span-5"
          title="Checks hold back bad data"
          text="When a check fails, the last good snapshot stays current, and nothing reads the bad one."
        >
          <img
            src={checks}
            width={840}
            height={1208}
            loading="lazy"
            className={`${CORNER} h-auto w-80 border shadow-md sm:w-96`}
            alt="Checks of the dataset features: a unique key, no nulls, a rule and a row count, all set to block."
          />
        </Panel>
        <Panel
          className="lg:col-span-7"
          title="Schedules run alone, until a person should decide"
          text="A trigger builds what is stale and skips the rest. Scores that go to customers can wait until somebody approves them."
        >
          <img
            src={triggers}
            width={1672}
            height={346}
            loading="lazy"
            className={`${CORNER} h-auto w-2xl shadow-md sm:w-188`}
            alt="Two triggers: weekly_scores builds the scores on Mondays at 05:00, monthly_retrain builds the model on the first day of the month."
          />
          <img
            src={approval}
            width={1184}
            height={436}
            loading="lazy"
            className="top-46 left-10 h-auto w-100 shadow-[4px_4px_0_var(--warning)] sm:top-51 sm:left-24 sm:w-124"
            alt="The dataset churn_scores waits for an approval, with a field for a comment and the buttons Approve and Reject."
          />
        </Panel>
        <Panel
          className="lg:col-span-7"
          title="Runs survive a restart"
          text="Temporal carries the builds, with retries for what fails. If a worker goes down, the run goes on once it is back."
        >
          <img
            src={steps}
            width={1184}
            height={896}
            loading="lazy"
            className={`${CORNER} h-auto w-120 shadow-md sm:w-148`}
            alt="The timeline of a run with eight steps, from summarize_activity to score_customers, each with its duration."
          />
        </Panel>
        <div className="self-start lg:col-span-5">
          <h3 className="text-heading font-heading">Also in the box</h3>
          <ul className="mt-4 border-t">
            {MORE.map(({ name, page, text }) => (
              <li key={name} className="border-b-1 border-b-border/25 py-2.75">
                <TextLink href={docs(page)} className="font-bold">
                  {name}
                </TextLink>{" "}
                {text}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
