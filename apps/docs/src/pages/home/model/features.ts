import assistant from "@images/assistant.png?w=1600&format=webp";
import assistantDark from "@images/assistant-dark.png?w=1600&format=webp";
import audit from "@images/audit-log.png?w=1600&format=webp";
import auditDark from "@images/audit-log-dark.png?w=1600&format=webp";
import comparison from "@images/data-comparison.png?w=1600&format=webp";
import comparisonDark from "@images/data-comparison-dark.png?w=1600&format=webp";
import charts from "@images/dataset-charts.png?w=1600&format=webp";
import chartsDark from "@images/dataset-charts-dark.png?w=1600&format=webp";
import files from "@images/files.png?w=1600&format=webp";
import filesDark from "@images/files-dark.png?w=1600&format=webp";
import whatIf from "@images/model-what-if.png?w=1600&format=webp";
import whatIfDark from "@images/model-what-if-dark.png?w=1600&format=webp";
import notebook from "@images/notebook.png?w=1600&format=webp";
import notebookDark from "@images/notebook-dark.png?w=1600&format=webp";
import python from "@images/python-editor.png?w=1600&format=webp";
import pythonDark from "@images/python-editor-dark.png?w=1600&format=webp";
import query from "@images/query.png?w=1600&format=webp";
import queryDark from "@images/query-dark.png?w=1600&format=webp";

import type { Crop, Picture } from "./picture";

type Feature = { title: string; text: string; page: string; picture: Picture; crop: Crop };

/** What else there is to see. Each one leads to its page of the documentation. */
export const FEATURES: Feature[] = [
  {
    title: "Files in git",
    text: "A project is a repository of YAML flows, Python steps and notebooks. The Studio, the command line and your editor work on the same files.",
    page: "concepts/projects",
    picture: { light: files, dark: filesDark },
    crop: { left: 0.191, top: 0, width: 0.58 },
  },
  {
    title: "An assistant with your own model",
    text: "Describe a change, and it appears on the canvas, unsaved. Connect OpenAI, Anthropic, or a server of your own.",
    page: "build/assistant",
    picture: { light: assistant, dark: assistantDark },
    crop: { left: 0.6885, top: 0.06, width: 0.3115 },
  },
  {
    title: "Python, tried on sample rows",
    text: "Write a step as a plain function on a Polars LazyFrame, and see its rows below the code.",
    page: "build/python-steps",
    picture: { light: python, dark: pythonDark },
    crop: { left: 0.037, top: 0, width: 0.6 },
  },
  {
    title: "SQL over all datasets",
    text: "Join any datasets in a query, and add the result to the flow or to a report.",
    page: "operate/explore-data",
    picture: { light: query, dark: queryDark },
    crop: { left: 0.191, top: 0, width: 0.62 },
  },
  {
    title: "Charts and profiles",
    text: "Look at every column of a dataset: distributions, filters, charts and correlations.",
    page: "operate/explore-data",
    picture: { light: charts, dark: chartsDark },
    crop: { left: 0.206, top: 0.378, width: 0.57 },
  },
  {
    title: "Ask a model what if",
    text: "Change the values of a row, and see what the model says and why.",
    page: "models/explain",
    picture: { light: whatIf, dark: whatIfDark },
    crop: { left: 0.69, top: 0.128, width: 0.28 },
  },
  {
    title: "Compare the data",
    text: "See which rows, columns and statistics differ between a branch and production.",
    page: "operate/compare-data",
    picture: { light: comparison, dark: comparisonDark },
    crop: { left: 0.2375, top: 0, width: 0.6 },
  },
  {
    title: "Notebooks",
    text: "Marimo notebooks run inside the Studio and read the data of your branch.",
    page: "build/notebooks",
    picture: { light: notebook, dark: notebookDark },
    crop: { left: 0.27, top: 0.17, width: 0.58 },
  },
  {
    title: "Made for teams",
    text: "Roles for each environment, single sign-on, service accounts, and a log of everything that somebody did.",
    page: "manage/members",
    picture: { light: audit, dark: auditDark },
    crop: { left: 0.191, top: 0, width: 0.62 },
  },
];
