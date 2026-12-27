import { TITLE } from "../components/Heading";
import { Shot } from "../components/Shot";
import { TextLink } from "../components/TextLink";
import model from "../images/model.png";
import { docs } from "../links";

const FACTS = [
  {
    title: "Know where a version came from",
    text: "Each one records its training data, commit, lockfile and parameters. MLflow keeps the runs.",
  },
  {
    title: "Measure it on rows it has not seen",
    text: "Metrics come from held-out rows, and stay honest when you search for hyperparameters.",
  },
  {
    title: "Decide when it changes",
    text: "A model is retrained when you ask for it or a schedule names it. Promote a version, or go back to an older one, without training again.",
  },
];

export function Models() {
  return (
    <section
      id="models"
      className="wrap grid items-center gap-12 py-section lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-18"
    >
      <div className="space-y-6">
        <h2 className={TITLE}>Train the model in the same flow</h2>
        <p className="max-w-[40em] text-pretty">
          Use any estimator with the scikit-learn interface, such as LightGBM or XGBoost, or fit the model in a Python
          function of your own.
        </p>
        <dl className="space-y-5">
          {FACTS.map(({ title, text }) => (
            <div key={title}>
              <dt className="text-heading font-heading">{title}</dt>
              <dd className="mt-1">{text}</dd>
            </div>
          ))}
        </dl>
        <p>
          <TextLink href={docs("models/train")}>Train a model</TextLink>
        </p>
      </div>
      <Shot
        src={model}
        width={1568}
        height={2000}
        // The page goes on below the picture.
        className="aspect-1568/1900 object-cover object-top"
        alt="The page of the model churn_model: its metric on validation and on evaluation, the number of versions, a ROC curve and a calibration curve."
      />
    </section>
  );
}
