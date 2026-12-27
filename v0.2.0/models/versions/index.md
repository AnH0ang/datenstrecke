Every build of a `train` or `train_python` transform is a version of its model. An environment uses one version at a time, the current one, and every transform of the environment that reads the model gets it. The **Models** page is where you see the versions and decide which one is current.

## See the versions of a model

1. Click **Models** in the sidebar.
2. Click the name of a model.

[![The page of the churn\_model model with its main metric on validation and on evaluation, the list of versions, and what the selected version was trained from](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-versions.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-versions.png>)

The cards at the top show the main metric of the current version, measured during training and by the `evaluate` transforms of the flow, the state of its checks, and the number of versions.

The **Versions** tab lists every version with its metric, the time of its training, and the environments that use it. Select a version to see what it was trained from:

- The training data and its fingerprint
- The commit of the project
- The lockfile of the Python environment
- The parameters of the estimator and the feature columns

With this record, you can tell exactly which data and which code led to a version.

## Compare two versions

1. On the **Versions** tab, select the checkboxes of two versions.
2. Click the **Compare** tab.

The comparison shows the metrics of both versions and the change between them.

## Promote or roll back a version

Training a new version in an environment makes it current there, if its checks pass. To choose another version by hand, move the pointer:

1. On the **Versions** tab, find the version.
2. Click **Promote** for a newer version, or **Roll back** for an older one.
3. Confirm.

Nothing is trained again. The transforms that read the model become stale, and they use the chosen version from their next build on.

You need the `model:promote` scope in the environment. The preset `operator` role has it.

## Open the model in MLflow

datenstrecke registers each version in MLflow, which comes with every installation. To see the run, its parameters, the trials of a hyperparameter search, and the stored model, click **Open in MLflow** on the model page.

## Related pages

- See [Train a model](<https://anh0ang.github.io/datenstrecke/v0.2.0/models/train/index.md>) for when a new version is trained.
- See [Evaluate and score](<https://anh0ang.github.io/datenstrecke/v0.2.0/models/evaluate-and-score/index.md>) for the checks that gate a version.
- See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/members/index.md>) to decide who can promote a model.
