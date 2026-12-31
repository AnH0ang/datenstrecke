---
title: "Explain a model"
description: "See which features matter and how, try single rows in the what-if form, find the smallest change that flips a prediction, and look at the trees of a model."
---

A metric says how good a model is, not what it does. The model page answers three more questions: what the model depends on, why it says what it says about a row, and what would have to change for another result.
All of it works for every kind of model, because it only asks the model for predictions.

## See what matters

The **Explanations** tab shows what the [`evaluate` transform](evaluate-and-score.md#evaluate-a-model) found out about the version:

| Plot | Question it answers |
| --- | --- |
| **Permutation importance** | How much worse does the model get when the values of a feature are shuffled? This can be compared between all kinds of models. |
| **Importance inside the estimator** | What does the estimator say itself? Only some estimators do, and each counts in its own way. |
| **Effects on single predictions** | In which direction does a feature push, and with which values? Each dot is a row. |
| **Partial dependence** | What does the model predict on average when one feature takes other values and everything else stays? Each thin line is a single row. |

![The Explanations tab of a model page with the permutation importance of each feature, and beside it the importance of each prepared column inside the estimator](../images/model-explanations.png)

Below the plots, **Two features at once** shows the average prediction for each pair of values of two features. Choose the features and click **Show**. When the best value of one feature depends on the other, the plot of a single feature can't show it, and this one can. The version answers it from a sample of its training data, so it needs no evaluation.

A feature with a high importance isn't a cause. The model uses what goes along with the outcome in the training data, and two features that say the same share their importance.

These plots take thousands of predictions. If your model is slow, set `explain: false` on the `evaluate` transform to leave them out.

## Try a row

The **What if** tab asks a version about a row that you type:

1. Open the **What if** tab. The form starts with the usual value of each feature in the training data.
1. Change the values. An empty field is a missing value.
1. Click **Predict**.

![The What if tab with the values of a row on the left, and the prediction and what moved it on the right](../images/model-what-if.png)

The answer has the prediction, the probabilities, and the features that moved the prediction away from the average. The first question takes a few seconds, because the model is loaded on a worker.

When the newest evaluation of the version has a [threshold](evaluate-and-score.md#choose-a-threshold), the form uses it.

### Find the smallest change

Below the prediction, **What would change it?** searches for the smallest changes that lead to another result:

1. To keep a value as it is, such as an age, click the lock beside its field.
1. Choose the class that you want. For a regression, enter the smallest or the largest value instead.
1. Click **Search**.

Each result changes as few values as possible, and those as little as possible. Every value of it occurs in the training data. To fill it into the form, click **Try it**.

You need the `dataset:preview` scope for this search, because its values come from real rows.

:::warning

A result says what would change the prediction, not the world. If a model learned that customers with many purchases stay, then giving somebody purchases doesn't make them stay.

:::

## Look at the trees

For a model that is made of trees, the **Trees** tab draws them one at a time. It reads the decision trees, forests, and gradient boosting of scikit-learn, and the trees of LightGBM and XGBoost, but not those of CatBoost. Of an [ensemble](train-auto.md), it shows the trees of all members, one member after the other.

A single decision tree explains itself. Of a model with hundreds of trees, each one shows only a small part of what the model does, so start with the plots above.

## How effects are computed

The effects are Shapley values. To find those of a row, datenstrecke turns another row into it, one feature after the other in a random order, and notes how much the prediction changes at each step. The effect of a feature is the average over 16 orders and as many other rows, and over 64 in the what-if form.

- The effects of all features of a row add up to the difference between its prediction and the average.
- For a classifier, they are parts of a probability: an effect of 0.12 makes the class 12 percentage points more likely.
- They are estimates. The same version gives the same values each time, but small differences between two features mean nothing.

The other rows come from a sample of up to 500 rows of the training data, which is stored beside the version. A version that was trained before datenstrecke kept such a sample can't give reasons. Train the model again.

## Related pages

- See [Add the reasons of each prediction](evaluate-and-score.md#add-the-reasons-of-each-prediction) to store the reasons of all scored rows.
- See [Read the warnings](evaluate-and-score.md#read-the-warnings) for what datenstrecke notices by itself.
- See [Manage model versions](versions.md) to write down what you found out.
