// The start page works without this file: it then shows one plan and the YAML file.

// What `datenstrecke plan` says about the churn example after an edit of each step.
const STEPS = [
  "summarize_activity",
  "join_features",
  "bin_recency",
  "rate_by_plan",
  "split_customers",
  "train_churn",
  "evaluate_churn",
  "score_customers",
];
const FEATURES = "flows/features.yaml";
const MODEL = "flows/model.yaml";
const EDITS = {
  summarize_activity: {
    file: FEATURES,
    diff: [
      ["", "n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')"],
      ["-", "spend: SUM(amount)"],
      ["+", "spend: SUM(amount) FILTER (WHERE amount > 0)"],
    ],
    builds: {
      join_features: "activity",
      bin_recency: "features",
      rate_by_plan: "features",
      split_customers: "features_binned",
      evaluate_churn: "churn_test",
      score_customers: "features_binned",
    },
  },
  join_features: {
    file: FEATURES,
    diff: [
      ["+", "- filter: country = 'DE'"],
      ["", "- join: {with: activity, on: [customer_id], how: left}"],
    ],
    builds: {
      bin_recency: "features",
      rate_by_plan: "features",
      split_customers: "features_binned",
      evaluate_churn: "churn_test",
      score_customers: "features_binned",
    },
  },
  bin_recency: {
    file: FEATURES,
    diff: [
      ["", "function: steps.features:bin_recency"],
      ["-", "params: {edges: [7, 30, 90]}"],
      ["+", "params: {edges: [7, 14, 30, 90]}"],
    ],
    builds: { split_customers: "features_binned", evaluate_churn: "churn_test", score_customers: "features_binned" },
  },
  rate_by_plan: {
    file: FEATURES,
    diff: [
      ["", "GROUP BY plan"],
      ["-", "ORDER BY churn_rate DESC"],
      ["+", "ORDER BY customers DESC"],
    ],
    builds: {},
  },
  split_customers: {
    file: MODEL,
    diff: [
      ["-", "into: {train: 0.8, test: 0.2}"],
      ["+", "into: {train: 0.7, test: 0.3}"],
      ["", "by: [customer_id]"],
    ],
    builds: { evaluate_churn: "churn_test" },
  },
  train_churn: {
    file: MODEL,
    diff: [
      ["", "estimator: lightgbm.LGBMClassifier"],
      ["-", "params: {n_estimators: 200, learning_rate: 0.05}"],
      ["+", "params: {n_estimators: 200, learning_rate: 0.1}"],
    ],
    // Only when the model is named too.
    builds: { evaluate_churn: "churn_model", score_customers: "churn_model" },
  },
  evaluate_churn: {
    file: MODEL,
    diff: [
      ["", "checks:"],
      ["-", "  - metric: {name: roc_auc, min: 0.75}"],
      ["+", "  - metric: {name: roc_auc, min: 0.8}"],
    ],
    builds: {},
    reuse: "1 check to run",
  },
  score_customers: {
    file: MODEL,
    diff: [
      ["", "connection: warehouse"],
      ["-", "path: ml/churn_scores.parquet"],
      ["+", "path: ml/scores.parquet"],
    ],
    builds: {},
  },
};

/** The action and the reason of every step after an edit of `edited`. */
function planFor(edited, retrain) {
  const { builds, reuse } = EDITS[edited];
  const asked = edited !== "train_churn" || retrain;
  return STEPS.map((step) => {
    if (step === "train_churn" && !(edited === step && retrain)) return [step, "keep", "rebuilt only on request"];
    if (step === edited && reuse) return [step, "reuse", reuse];
    if (step === edited) return [step, "build", "definition changed"];
    if (asked && builds[step]) return [step, "build", `upstream rebuilt: ${builds[step]}`];
    return [step, "reuse", "current"];
  });
}

function summarize(plan) {
  const count = (action) => plan.filter(([, found]) => found === action).length;
  const [build, reuse, keep] = ["build", "reuse", "keep"].map(count);
  const parts = [
    build ? `${build} ${build === 1 ? "step builds" : "steps build"}` : "Nothing builds",
    reuse ? `${reuse} ${reuse === 1 ? "is" : "are"} reused` : "",
    keep ? `${keep} is kept` : "",
  ].filter(Boolean);
  return `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}.`;
}

function element(tag, text, attributes = {}) {
  const made = document.createElement(tag);
  made.textContent = text;
  for (const [name, value] of Object.entries(attributes)) made.setAttribute(name, value);
  return made;
}

function startDemo(demo) {
  const buttons = [...demo.querySelectorAll("[data-step]")];
  const [diff, file, summary, body, also, retrain] = ["diff", "diff-file", "summary", "plan", "also", "retrain"].map(
    (id) => document.getElementById(id),
  );

  const show = (edited) => {
    const plan = planFor(edited, retrain.checked);
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(button.dataset.step === edited));
      button.dataset.action = plan.find(([step]) => step === button.dataset.step)[1];
    }
    file.textContent = EDITS[edited].file;
    diff.replaceChildren(
      ...EDITS[edited].diff.map(([sign, line]) => element(sign === "+" ? "ins" : sign === "-" ? "del" : "span", line)),
    );
    also.hidden = edited !== "train_churn";
    summary.textContent = summarize(plan);
    body.replaceChildren(
      ...plan.map(([step, action, reason]) => {
        const row = element("tr", "", { "data-action": action });
        const cell = document.createElement("td");
        cell.append(element("span", action));
        row.append(element("th", step, { scope: "row" }), cell, element("td", reason));
        return row;
      }),
    );
  };

  let edited = "join_features";
  for (const button of buttons) {
    button.addEventListener("click", () => {
      edited = button.dataset.step;
      show(edited);
    });
  }
  retrain.addEventListener("change", () => show(edited));
  retrain.checked = false;
  show(edited);
}

function startTabs(root) {
  const tabs = [...root.querySelectorAll("[role=tab]")];
  const choose = (chosen) => {
    for (const tab of tabs) {
      tab.setAttribute("aria-selected", String(tab === chosen));
      tab.tabIndex = tab === chosen ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).hidden = tab !== chosen;
    }
  };
  for (const [index, tab] of tabs.entries()) {
    tab.addEventListener("click", () => choose(tab));
    tab.addEventListener("keydown", ({ key }) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[key];
      if (!step) return;
      const next = tabs[(index + step + tabs.length) % tabs.length];
      choose(next);
      next.focus();
    });
  }
}

function startCopy(button) {
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.parentElement.querySelector("code").textContent);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Select and copy";
    }
    setTimeout(() => (button.textContent = "Copy"), 2000);
  });
}

startDemo(document.getElementById("demo"));
document.querySelectorAll("[data-tabs]").forEach(startTabs);
document.querySelectorAll("[data-copy]").forEach(startCopy);
