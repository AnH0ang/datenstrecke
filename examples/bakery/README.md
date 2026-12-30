# Bakery

A chain with eight bakeries wants to know how much it will sell. Bake too little, and customers leave. Bake too much,
and bread is thrown away.

## Where to start

1. [Sales](flows/sales.yaml) builds [`sales_days`](flows/sales.yaml#sales_days): one row for each shop, product and
   day. The two weeks to come are in there as well, with everything that is known about them.
2. [Baking](flows/baking.yaml) learns from all 40 series at once and forecasts each of them for two weeks. The
   [`baking_plan`](flows/baking.yaml#baking_plan) turns that into trays.
3. [Outlook](flows/outlook.yaml) forecasts the revenue of each product for the next three months.

The report [What comes next](reports/planning.yaml) shows the results.

## Try it

- **Plan a promotion.** Add a line to the file `promotions.csv` with a product, two days of the coming two weeks and a
  discount. Build `baking_plan` and see how many trays are added. The model stays as it is. A product can only have one
  promotion at a time, and the check of `sales_days` stops a second one.
- **Ask what would happen.** Open the model `sales_model`, click **Try other plans** under the chart, and change
  `discount` or `open` for some days.
- **Take less risk.** Raise the parameter `buffer` to 1, and the plan goes up to the upper end of the range.
- **Compare more algorithms.** Set `preset: best` in `learn_sales`. That takes much longer.

## Good to know

- One of the shops opened a few months ago. Its forecasts are still good, because one model learns from all shops.
- Both models have to be better than a simple rule: the check of the metric `mase` stops a version that isn't.
