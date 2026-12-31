import assistant from "@images/assistant.png?w=1600&format=webp";
import audit from "@images/audit-log.png?w=1600&format=webp";
import comparison from "@images/data-comparison.png?w=1600&format=webp";
import charts from "@images/dataset-charts.png?w=1600&format=webp";
import files from "@images/files.png?w=1600&format=webp";
import whatIf from "@images/model-what-if.png?w=1600&format=webp";
import notebook from "@images/notebook.png?w=1600&format=webp";
import python from "@images/python-editor.png?w=1600&format=webp";
import query from "@images/query.png?w=1600&format=webp";

import type { Crop } from "./crop";

type Feature = { title: string; text: string; page: string; picture: string; crop: Crop };

/** What else there is to see. Each one leads to its page of the documentation. */
export const FEATURES: Feature[] = [
  {
    title: "Files in git",
    text: "A project is a repository of YAML flows, Python steps and notebooks. The Studio, the command line and your editor work on the same files.",
    page: "concepts/projects",
    picture: files,
    crop: { left: 0.191, top: 0, width: 0.58 },
  },
  {
    title: "An assistant with your own model",
    text: "Describe a change, and it appears on the canvas, unsaved. Connect OpenAI, Anthropic, or a server of your own.",
    page: "build/assistant",
    picture: assistant,
    crop: { left: 0.6885, top: 0.06, width: 0.3115 },
  },
  {
    title: "Python, tried on sample rows",
    text: "Write a step as a plain function on a Polars LazyFrame, and see its rows below the code.",
    page: "build/python-steps",
    picture: python,
    crop: { left: 0.037, top: 0, width: 0.6 },
  },
  {
    title: "SQL over all datasets",
    text: "Join any datasets in a query, and add the result to the flow or to a report.",
    page: "operate/explore-data",
    picture: query,
    crop: { left: 0.191, top: 0, width: 0.62 },
  },
  {
    title: "Charts and profiles",
    text: "Look at every column of a dataset: distributions, filters, charts and correlations.",
    page: "operate/explore-data",
    picture: charts,
    crop: { left: 0.206, top: 0.378, width: 0.57 },
  },
  {
    title: "Ask a model what if",
    text: "Change the values of a row, and see what the model says and why.",
    page: "models/explain",
    picture: whatIf,
    crop: { left: 0.69, top: 0.128, width: 0.28 },
  },
  {
    title: "Compare the data",
    text: "See which rows, columns and statistics differ between a branch and production.",
    page: "operate/compare-data",
    picture: comparison,
    crop: { left: 0.2375, top: 0, width: 0.6 },
  },
  {
    title: "Notebooks",
    text: "Marimo notebooks run inside the Studio and read the data of your branch.",
    page: "build/notebooks",
    picture: notebook,
    crop: { left: 0.27, top: 0.17, width: 0.58 },
  },
  {
    title: "Made for teams",
    text: "Roles for each environment, single sign-on, service accounts, and a log of everything that somebody did.",
    page: "manage/members",
    picture: audit,
    crop: { left: 0.191, top: 0, width: 0.62 },
  },
];
