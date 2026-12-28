---
title: "Manage model versions"
description: "See the versions of a model, compare up to four of them or different models, write notes and a model card, and promote or roll back the version that an environment uses."
---

Every build of a transform that trains a model, such as `train` or `train_clusters`, is a version of that model.
An environment uses one version at a time, the current one, and every transform of the environment that reads the model gets it.
The **Models** page is where you see the versions and decide which one is current.

## See the versions of a model

1. Click **Models** in the sidebar.
1. Click the name of a model.

![The page of the churn_model model with its main metric on validation and on evaluation, the list of versions, and what the selected version was trained from](../images/model-versions.png)

The cards at the top show the main metric of the current version, measured during training and by the `evaluate` transforms of the flow, the state of its checks, and the number of versions.

The **Versions** tab lists every version with its estimator, its metric, the time of its training, and the environments that use it. Select a version to see what it was trained from:

- The training data and its fingerprint
- The commit of the project
- The lockfile of the Python environment
- The parameters of the estimator and the feature columns

With this record, you can tell exactly which data and which code led to a version.

A model that learned without a target opens with what it found: the [**Clusters**](clusters.md#read-the-page-of-a-clustering) or the [**Anomalies**](anomalies.md#read-the-page-of-the-model). It has no tabs for a training, an evaluation, and explanations. One that forecasts opens with [how the series go on](forecast.md#read-the-page-of-the-model).

## See how a version came about

Select a version on the **Versions** tab, and then click the **Training** tab. It shows what applies to the version:

- The [leaderboard](train-auto.md#read-the-leaderboard) of the algorithms that competed
- What the [search for hyperparameters](train.md#search-for-hyperparameters) tried
- Each metric with its spread over the folds
- For a classifier, how well each class was found

## Get the training code

You can take a version as the start for your own experiments:

1. On the **Versions** tab, select a version.
1. On the right, click **Training code**.
1. Copy the code, or enter a name and click **Add to the notebooks**.

The code is a [marimo notebook](../build/notebooks.md) that prepares the features, fits the model, and measures it, all with plain scikit-learn. It uses the parameters that the search found, so it fits the same model as long as the training data is the same.

To add a notebook, you need a branch other than `main` and the scope `code:write`. On the command line, [`datenstrecke export`](../reference/cli.md#export) prints the code of the current version.

## Compare versions

1. On the **Versions** tab, select the checkboxes of up to four versions.
1. Click the **Compare** tab.

The comparison shows the metrics that were measured during training, those of the newest evaluation, and what each version was trained from. With two versions, it also shows the change between them.
Below the table, the curves of the evaluations lie over each other.

![The Compare tab with what two versions were trained from, and their curves over each other](../images/model-compare.png)

### Compare different models

Two evaluations are hard to compare when they read different rows. **On the same rows** on the **Compare** tab asks each model about the very same rows:

1. Select a version on the **Versions** tab, and then click the **Compare** tab. If you ticked versions, those are compared.
1. Under **Add a model…**, choose another model of the project. Its current version is added, and up to four fit beside each other.
1. If the version has several evaluations, choose at the top right whose rows to use.

The models have to predict the same column, and the rows need the features of all of them. The table marks the best value of each metric, and with two models the difference. Below it, their curves lie over each other. The metrics are the ones of the `evaluate` transform, with its threshold, its profit, and your own functions.

This takes a few seconds, because every model is loaded on a worker. With more than 50,000 rows, a sample is used.

## Write notes and tags

A number doesn't say why a version was kept. To write it down, select the version on the **Versions** tab and click **Add** under **Notes**. Tags are short words, such as `candidate`, that show up in the list of versions.

Notes belong to one version and are deleted with it. You need the `model:write` scope. The preset `analyst`, `developer`, and `operator` roles have it.

## Write a model card

A model card tells others whether they can use a model. Most of it is known already: the training data, the features, the parameters, the metrics, the groups, and the warnings. You add what only a person can say:

1. Click the **Card** tab.
1. Enter the purpose of the model, its limitations, and a contact. They hold for all versions.
1. Click **Save**.

The page beside the form is the card of the version that you selected, with the curves of its newest evaluation. To print it or to save it as a PDF, click **Print**. To keep it beside a decision or to send it to somebody, click **Download** and choose a format:

- **As a page (HTML)** is one file that opens in every browser and needs no connection.
- **As Markdown** fits into a repository or a wiki. It has the same content without the curves.

## Promote or roll back a version

Training a new version in an environment makes it current there, if its checks pass.
To choose another version by hand, move the pointer:

1. On the **Versions** tab, find the version.
1. Click **Promote** for a newer version, or **Roll back** for an older one.
1. Confirm.

Nothing is trained again. The transforms that read the model become stale, and they use the chosen version from their next build on.

You need the `model:promote` scope in the environment. The preset `operator` role has it.

## Open the model in MLflow

datenstrecke registers each version in MLflow, which comes with every installation.
To see the run, its parameters, the trials of a hyperparameter search, and the stored model, click **Open in MLflow** on the model page.

Each project has a workspace of its own in MLflow, with the same name. When you delete the project, its workspace is deleted along with the models. If MLflow can't be reached at that moment, the project is deleted all the same, and the log of the API says that the workspace may still be there. Delete it in MLflow before you create a project with the same key, or the new one goes on counting the versions of the old one.

## Related pages

- See [Train a model](train.md) for when a new version is trained.
- See [Evaluate and score](evaluate-and-score.md) for the checks that gate a version.
- See [Explain a model](explain.md) for what a version depends on.
- See [Watch a model in use](monitor.md) to notice when the current version gets worse.
- See [Members and roles](../manage/members.md) to decide who can promote a model.
