<div align="center">
  <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/public/logo.svg" alt="" width="72">
  <h1>datenstrecke</h1>
  <p>The low-code studio for Polars pipelines and machine learning, with every step in git.</p>
  <p>
    <a href="https://anh0ang.github.io/datenstrecke/docs/">Documentation</a> ·
    <a href="https://anh0ang.github.io/datenstrecke/docs/quickstart/">Quickstart</a> ·
    <a href="https://anh0ang.github.io/datenstrecke/docs/self-hosting/docker-compose/">Self-hosting</a> ·
    <a href="https://demo.datenstrecke.com">Demo</a>
  </p>
</div>

![The Studio with the flow of the churn example: datasets and transforms on the canvas, and the inspector of the selected node](https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/flow-canvas.png)

## Highlights

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/query-builder.png" alt="The query builder: the steps on the left, the form of the selected step, and sample rows after it"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/build/transform-data/">Low code</a></b><br>
      Transform data in a query builder that shows the rows after each step.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/python-editor.png" alt="The editor of a Python transform: the columns of its input, the code, and the rows of the last run"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/build/python-steps/">Python and SQL</a></b><br>
      Write a step in SQL or as a plain Python function, and try it on sample rows.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/dataset-charts.png" alt="The Charts tab of a dataset with bars for the mean spend of each country, in one color for each plan"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/explore-data/">Look at the data</a></b><br>
      Column profiles, filters, charts and correlations for every dataset.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/query.png" alt="The Query page: the datasets on the left, a query that joins two of them, and its rows"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/explore-data/#query-all-datasets-with-sql">SQL over all datasets</a></b><br>
      Join any datasets in a query, and add the result to the flow or to a report.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/model-evaluation.png" alt="The Evaluation tab of a model: a slider for the threshold, the confusion matrix, the profit, and two curves"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/models/train/">Train models</a></b><br>
      Let several algorithms compete, or train any estimator with the scikit-learn interface. Find clusters and anomalies, and forecast series over time.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/model-what-if.png" alt="The What if tab of a model: the values of a row on the left, the prediction and what moved it on the right"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/models/explain/">Understand models</a></b><br>
      See what a model depends on and where it fails, compare its versions and promote one. <a href="https://mlflow.org">MLflow</a> keeps track.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/report.png" alt="A report with four key figures, the trips of each week as stacked areas, and the share of members as bars"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/reports/">Share reports</a></b><br>
      Put key figures, charts, tables and texts on a page for people who don't build flows.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/notebook.png" alt="A marimo notebook inside the Studio, with cells that read a dataset"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/build/notebooks/">Notebooks</a></b><br>
      <a href="https://marimo.io">marimo</a> notebooks run inside the Studio and read the data of your branch.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/changes.png" alt="The Changes page of a branch: the diff of a flow, the checks before publishing, and the plan for prod"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/publish/">Safe to publish</a></b><br>
      A branch shows its diff and the plan for production before it is merged. Checks stop bad data, and approvals wait for a person.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/data-comparison.png" alt="The comparison of a dataset between prod and a branch, with the old value in front of the new one"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/compare-data/">Compare the data</a></b><br>
      See which rows, columns and statistics differ between a branch and production.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/triggers.png" alt="The Triggers page with triggers on a schedule, on new data, after another trigger, and on a call"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/operate/triggers/">Runs that last</a></b><br>
      Schedules and other triggers, retries and runs that survive a restart, on <a href="https://temporal.io">Temporal</a>.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/assistant.png" alt="The assistant beside the canvas: a question, the answer, and a list of the changes with an Undo button"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/build/assistant/">An assistant with your own model</a></b><br>
      Describe a change, and it appears on the canvas, unsaved. It also says why a build failed. Connect OpenAI, Anthropic, or a server of your own.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/files.png" alt="The Files page with the file tree of a project and a flow in YAML, open in the editor"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/concepts/projects/">Files in git</a></b><br>
      A project is a repository of YAML flows, Python steps and notebooks. The Studio, the command line and your editor all work on the same files.
    </td>
    <td width="50%" valign="top">
      <img src="https://raw.githubusercontent.com/AnH0ang/datenstrecke/main/apps/docs/content/docs/images/audit-log.png" alt="The audit log with the time, the person, the operation, the environment, and the outcome of each entry"><br>
      <b><a href="https://anh0ang.github.io/datenstrecke/docs/manage/members/">Made for teams</a></b><br>
      Roles per environment, service accounts and an <a href="https://anh0ang.github.io/datenstrecke/docs/manage/audit-log/">audit log</a>.
    </td>
  </tr>
</table>

And what a picture can't show:

- **[Builds only what changed](https://anh0ang.github.io/datenstrecke/docs/concepts/snapshots/)**: each result is an immutable snapshot, found by a fingerprint of everything it was made from. Branches share the snapshots they did not touch.
- **[Ready for AI agents](https://anh0ang.github.io/datenstrecke/docs/reference/mcp/)**: an MCP server lets an agent work on a branch, with only the scopes that you give it.
- **[No server needed](https://anh0ang.github.io/datenstrecke/docs/quickstart-cli/)**: the engine builds the same project on a laptop, from the command line.

## Is it for you?

datenstrecke is for analysts, data scientists, and small data teams who build pipelines and models from tables, and who want to run them on their own machines.

**It fits** when you:

- like to work on a canvas, and still want to read in git what somebody changed
- want to try a change on real data before it reaches production
- have to explain why a model predicts what it does
- need pipelines on a schedule without a paid plan

**Something else fits better** when you:

- need hundreds of ready connectors, loops, or components to share: [KNIME](https://www.knime.com) or [Dataiku](https://www.dataiku.com)
- keep all data in a warehouse and write SQL only: [dbt](https://www.getdbt.com)
- schedule jobs of any kind, not only pipelines of tables: [Dagster](https://dagster.io) or [Airflow](https://airflow.apache.org)
- have to answer from a model within milliseconds: a scored row takes seconds here
- need something that has proved itself for years: the first release is from December 2026, and the file formats can still change before 1.0

If you know another tool, start with [Coming from KNIME](https://anh0ang.github.io/datenstrecke/docs/guides/coming-from-knime/) or [Coming from Excel](https://anh0ang.github.io/datenstrecke/docs/guides/coming-from-excel/).

## Getting started

A demo of the Studio runs at [demo.datenstrecke.com](https://demo.datenstrecke.com). Anybody can sign up there, and a new account sees a project once somebody gives it a role in it. To try everything right away, run datenstrecke yourself:

**With the Studio**, you need [Docker](https://docs.docker.com/get-docker/) with Compose 5.3 or newer. One command starts everything:

```bash
curl -fL https://github.com/AnH0ang/datenstrecke/releases/latest/download/docker-compose.local.yml | docker compose -f - up -d --wait
```

Open <http://localhost:8080>, and sign in with `admin@example.com` and `datenstrecke`. Create a project from the churn example, and click **Build**. The [quickstart](https://anh0ang.github.io/datenstrecke/docs/quickstart/) goes on from there.

The download has 1.3 GB, and the stack needs about 2.5 GB of memory and 8 GB of disk space. It answers only on your own computer.

**Without a server**, the engine needs only [uv](https://docs.astral.sh/uv/):

```bash
uvx datenstrecke init churn --template churn
cd churn && uv run datenstrecke build
```

**On a server of your own**, see [Deploy with Docker Compose](https://anh0ang.github.io/datenstrecke/docs/self-hosting/docker-compose/) or [on Kubernetes](https://anh0ang.github.io/datenstrecke/docs/self-hosting/kubernetes/).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) says how to start the stack from the sources, and describes the repository, the recipes for development and what is not built yet. If you find a security hole, please report it as [SECURITY.md](SECURITY.md) says, and not in a public issue.

## License

Copyright 2026 An Hoang. Licensed under the [Apache License 2.0](LICENSE).
