# Churn

Which customers are about to leave, from what they did in the last weeks.

1. [Features](flows/features.yaml) turns events into one row per customer: [`features`](flows/features.yaml#features).
2. [Model](flows/model.yaml) trains `churn_model` on them, measures it, and writes a score for every customer to
   `churn_scores`.

The parameter `train_start` says how far back the events are read.
