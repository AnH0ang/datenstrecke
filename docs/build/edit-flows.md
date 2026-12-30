---
title: "Edit a flow"
description: "Add, connect, and change datasets and transforms on the canvas, in forms, or as YAML, and save your edits as a commit."
---

The **Flow** page is where you build.
It shows the flows of a project as a graph and edits the same YAML files that the command line reads.
Every edit on the canvas is an edit to a flow file, so you can switch between the graph and the text at any time.

![The Flow page: the graph of the churn example on the canvas, the toolbar at the bottom, and the inspector of the selected node on the right](../images/flow-canvas.png)

## Before you begin

Switch to a branch. The `main` branch is read-only, so the Studio asks you to create a branch before you edit.
To create one, click the branch switcher in the header, and then click **Create branch**.

## Find your way around

The page has four areas:

- **The header.** It says where you are: the branch, the page, and the flow. Click the branch or the flow to switch to another one. On a branch, the **Save** and **Publish** buttons are on the right.
- **The canvas.** It shows the datasets and the transforms of the project, and a line for each input and output of a transform. A frame groups the nodes of one flow.
- **The toolbar.** It floats at the bottom of the canvas and holds the **Add** button, a button for a note, undo and redo, **Tidy up**, the colors, the **More** menu, the search field, and the **Build** button.
- **The inspector.** It opens on the right when you select a node, and shows the node as a form. The same pane has a tab for the [assistant](assistant.md).

The top left corner of the canvas shows the state of the last run, how many steps are stale when something has to be built again, and the result of the check.
The top right corner opens the text of the flow, and the assistant while the pane on the right is closed.

The Studio checks the project after every edit, without reading data. The badge on the canvas reads **Check passed** or shows the number of problems. To see the problems with their file and line, click the badge.

## Read the canvas

The canvas shows two kinds of nodes, and they look different:

- **A dataset** is a square card. Its header has the color of its kind: table, model, or evaluation. The card shows the name, one fact, which is the number of rows, the version, or the main metric, and the state: fresh, stale, the result of the checks, or waiting for an approval. An external dataset also shows its connection.
- **A transform** is a smaller, rounder block in a neutral color. It shows its name, with its type as a caption.

A transform lists its ports as rows, with the inputs on its left edge and the outputs on its right edge.
The shape of a port says what it takes: a round port takes a dataset, and a diamond takes a model.
A required port without a line stays visible and hollow, so you see what a transform still needs.
A transform that only takes `data` and gives `data` lists no ports. Its two ports sit in the middle of its sides.
The line of a model is dashed, so you can tell it from the lines that carry rows.

When you zoom out, a node shows only its name, and from further away only the color of its state.

## Add a dataset or a transform

To go on from a dataset, use the plus on its edge:

1. Point to the edge of the dataset where its line starts, and then click the plus. A dataset that nothing reads yet always shows it.

    A placeholder for the new transform appears behind the dataset, with a picker beside it.

1. Choose a transform. The picker offers only the transforms that can read the dataset.

    The Studio creates the transform together with the dataset that it writes, and opens it in the inspector.

1. In the inspector, fill in the form. Required fields are marked with an asterisk.

![The picker beside the placeholder of a new transform, with a tab for each family of transforms](../images/add-after.png)

To choose the place yourself, drag a line from the plus into empty space. The placeholder follows the pointer, and the picker opens where you let go.
The Studio puts the new transform near that place and keeps it clear of the other nodes. When the canvas shows groups, or all flows at once, the Studio chooses the place.

The picker starts with the tab **Suggested**, which holds the transforms that are likeliest to come next, the best first. The order depends on the dataset: a part of a split that's meant for training suggests `train`, and any other part suggests `evaluate`. The more your project grows, the more its own habits count. A hint such as **6× after a table** says how often the project has done the same.
The other tabs hold the rest: **Steps and code**, **Rows**, **Combine**, **Reshape**, **Models**, and **Connections**. Transforms that a [plugin](plugins.md) adds are under **From packages**.
You can also type what you want to do. For example, `duplicates` finds `unique`, and `polygon` finds `join_area`.

To add a dataset, or a transform that reads nothing yet, click **Add** on the toolbar. It opens the same picker with **dataset** as one more choice. If a dataset is selected, a new transform reads it.

![The picker of the Add button, with dataset as the first suggestion](../images/add-node.png)

To put a transform in front of an input, point to the line that leads into a transform, and then click the plus on it.

A dataset that is written with the mode `append` or `merge` has no plus, because no transform can read it.

To start from a file instead, drag a data file such as Parquet, CSV, or Excel onto the canvas. The Studio uploads the file and adds a dataset that reads it.

## Type or paste a small table

A small table that no system knows, such as the names of districts or the price of each plan, can stand in the flow itself:

1. Copy the cells in a spreadsheet, click the canvas, and then press <kbd>Cmd+V</kbd>.

    To type the table instead, click **Add**, and then choose **table**.

1. In the **Name** field, enter a name for the dataset.
1. Check the columns. The first row becomes their names when it reads like names, and each column gets a type that fits its values. To choose another type, use the list below the name.
1. Click **Add the table**.

![The dialog for a small table with the name plan_prices and three rows in the columns plan, price, and since](../images/typed-table.png)

In the grid, <kbd>Enter</kbd> goes down and <kbd>Tab</kbd> goes to the next cell. Both add a row at the end. A cell that doesn't fit the type of its column is red.
To change the rows later, double-click the dataset, or use the grid in the inspector.

The rows are kept in the flow file, so they have a history and are published with the branch. A typed table holds up to 1,000 rows. For more, upload a file. See the [dataset reference](../reference/datasets.md#typed-tables).

## Change a node

1. On the canvas, click the node.
1. In the inspector, change the node. What the inspector shows depends on the kind of node:

    | Node | The inspector shows |
    | --- | --- |
    | A dataset | **Settings**, with the description, the [owner, tags, and label](../operate/datasets.md#say-who-answers-for-a-dataset), where it lives, and whether it keeps a snapshot. **Schema**, with a description for each column. The [assistant](assistant.md#write-missing-descriptions) can propose them. **Checks**. See [Check your data](checks.md). |
    | A transform | **Form**, with its inputs and outputs first, and then the settings of its type. For a transform of rows, such as `query`, `join`, or `sql`, **Code** shows it as Polars code. A `python` transform opens with its **Code**, which you [edit in place](python-steps.md#write-the-code-in-the-studio). |

    Both also have a **YAML** tab with the entry of the node in its file.

    The forms follow from the schema of the file format, so they offer only values that are valid.

1. To rename, duplicate, group, or delete the node, click the **Actions** button at the top of the inspector.

Renaming a dataset changes every input and output that names it.
A transform and the datasets that it writes belong together: deleting one deletes the other, and the dialog says what goes along.

## Connect and disconnect nodes

A line on the canvas is an entry in the `inputs` or the `outputs` of a transform.

To connect a dataset to a transform, drag a line from the plus on the edge of the dataset to an input port of the transform.
While you drag, the ports of another kind fade, so a dataset doesn't end up on a port that takes a model.
You can also drop the line on the transform itself. The dataset then goes to the first free port of its kind.
On a `query`, `concat`, or `sql` transform whose `data` port is taken, it becomes a new input with a port named after the dataset. To change the name of that port, use the inspector.

The inspector of a transform lists the same inputs and outputs, so you can also choose the datasets there.

To disconnect a dataset from a transform, click the line between them, and then click **Disconnect**. If the port is required, it stays on the transform, hollow, until it gets a new line.
The line from a transform to a dataset that it writes can't be removed on the canvas. To write another dataset, change the name under **Outputs** in the inspector.

## Rename a column

A new name for a column affects everything that comes after it. The Studio helps in three ways.

To rename a column where it's made:

1. Select the dataset, and then open the **Schema** tab.
1. Click the name of the column. This works for a dataset that a `query` transform writes, and for a typed table.
1. Enter the new name. The dialog lists every place after the dataset that means the column.
1. Clear the checkbox of a place that should stay as it is, and then click **Replace**.

![The dialog that renames the column tenure_days, with a list of the places that change and a checkbox for each](../images/column-rename.png)

If you rename a column in another way, for example with a `rename` step in the query builder, the canvas notices it. A message says how many places still have the old name. To see and change them, click **Update**.

In both cases, the Studio follows the column from transform to transform. It stops where a step leaves the column out or computes a new one with the same name. When only one side of a join has the new name, the step gets `left_on` and `right_on`.
Some places can't be changed for you, such as a function in a Python file. The dialog names them.

To replace a column everywhere, press <kbd>R</kbd>, or click **Find and replace a column** in the **More** menu of the toolbar. Choose the column and enter the new name. The dialog lists every place in all flows: ops, SQL, checks, descriptions, the settings of models, and quoted names in the Python code of a flow. Texts that only contain the same word aren't listed.

All of these are edits like any other, so undo takes them back in one step.

## Write a note

A note is a remark on the canvas. It explains why something is the way it is, and it changes nothing in a build.

1. Select the node that the note is about, and then press <kbd>N</kbd>. To put the note into an empty place, click the canvas with the right button, and then click **Add a note**.
1. Type the text. To choose another color, click it below the text.
1. Click anywhere else.

To change a note, click it. A note without a text disappears.

Notes are saved in the flow file, so everybody sees them. A note stands beside its node, also when the layout changes. If you drag it to another place, only your browser knows about that place.

## Leave a transform out of a build

To disable a transform, select it and press <kbd>D</kbd>, or click **Disable** in its menu. A dataset stands for the transform that writes it. To disable a whole group, use the menu in the frame of the group.

No build runs a disabled transform, also not when it's named as a target. The canvas shows it hatched. What it wrote before stays, and the transforms that read it use that snapshot. If it has never written anything, the transforms after it can't run either, and the plan says so.

To enable it again, press <kbd>D</kbd> once more. Disabling is saved in the flow file as `enabled: false`, so it's published with the branch.

## Search on the canvas

To find nodes, press <kbd>/</kbd> or click the search field of the toolbar, and type a part of what you look for. The search looks at everything that a node holds:

- Its name, its type, its description, and its columns
- The steps of a `query` transform with their expressions, the SQL of a `sql` transform, and every other setting
- The checks of a dataset
- The Python code of a transform, also when it stands in a file of the project

What doesn't fit fades. A bar above the toolbar says how many hits there are:

- **To step through the hits**, press <kbd>Enter</kbd>, or <kbd>Shift+Enter</kbd> to go back. The canvas moves to each hit and selects it, also when it was hidden or collapsed. The bar says where in the node the text is, such as **in step 2, Add columns**.
- **To see only nodes in some state**, click **Failed**, **Stale**, **Disabled**, or **Warnings**. Each says how many there are. This also works without a text. A transform and the datasets that it writes count as one.
- **To end the search**, press <kbd>Esc</kbd> in the search field, or close the bar.

If you look at one flow, the bar also says how many hits are in the others. Click the number of stale steps in the top left corner of the canvas to find them.

The address of the page holds the search, so you can send it to a teammate.

## Group nodes

A group is a frame around datasets and transforms that belong together. It changes nothing in the data, and nothing is built again.

1. Select the nodes. To select several, hold <kbd>Shift</kbd> and drag a box around them.
1. Press <kbd>Cmd+G</kbd>, or click **Group** in their menu.
1. Enter a name, and then click **Group**.

A group can hold other groups. To put one into another, name both with a slash between them: `sales/cleaning` is the group `cleaning` in the group `sales`. In the flow file, this path stands in the field `group` of each node:

```yaml title="flows/main.yaml"
transforms:
  drop_duplicates:
    type: unique
    group: sales/cleaning
```

The menu in the frame of a group acts on everything in it, at every level:

- **Build**, **Build with everything after**, and **Disable** take all nodes of the group.
- **Rename or move** gives the group another name, or another path to move it into another group.
- **Ungroup** takes only this frame away. Its nodes and the groups in it go into the group around it.

If a group holds nothing but one other group, the two share a frame.

## Show less of a large flow

Everything in this section affects only what your browser shows.

- **To collapse a group**, click the arrow in its frame. The group becomes one card, which hides everything in it, also other groups, and shows the worst state of its members. To expand it, click the card. **Collapse all groups** is in the **More** menu of the toolbar.
- **To hide everything before or after a node**, select it and press <kbd>[</kbd> or <kbd>]</kbd>, or use its menu. A number at the corner of the node says how many nodes are hidden there. To bring them back, click the number.

![The canvas with a note beside the dataset features_binned, a hatched disabled transform, and a number for the nodes that are hidden after features_binned](../images/canvas-views.png)

The top left corner of the canvas says how much is hidden in total. Click it to show everything.
If you pick a hidden node in the command bar or in the list of problems, the canvas brings it back.

## Arrange the canvas

The Studio computes the position of every node from the graph, so a flow file holds no coordinates.
To arrange the canvas for yourself, drag a node. It snaps to a grid, and the frame of its flow follows it.

The positions that you choose are kept in your browser, for each project and flow. They aren't saved to the files, so a teammate sees the computed layout.

To go back to the computed layout, click **Tidy up** on the toolbar. To switch between a layout from left to right and one from top to bottom, open the **More** menu of the toolbar.

## Preview the rows of a dataset

To see the first rows of a dataset before you build it, select it and press <kbd>P</kbd>. The **Preview** panel opens at the bottom of the canvas. With a transform selected, the panel shows the rows that the transform would write.
The preview runs the transforms on a sample: at most 100,000 rows of each dataset that they read.

## Export a flow

To show a flow to somebody who doesn't use the Studio, open the **More** menu of the toolbar and choose a format:

| Export | What you get |
| --- | --- |
| **Picture (PNG)** or **Picture (SVG)** | Everything on the canvas, also what is outside of the window, in the arrangement and the colors that you see. What a selection or a search fades is drawn like the rest. |
| **Document (HTML)** | One file with the picture and a description of every dataset and transform: columns, checks, steps, SQL, code, and notes. It opens in any browser and can be printed as a PDF. |

An export holds what the canvas shows: one flow or all of them, without what is hidden or collapsed in the picture. It includes edits that you haven't saved.

## Edit as YAML

To see the text behind the graph, click **YAML** at the top right of the canvas.
The editor completes field names, validates the file against the schema of the file format, and marks problems on the line where they occur.

To edit any file of the project, including Python files and tests, click **Files** in the sidebar.

## Save your edits

Edits stay in your browser until you save them. A build doesn't include unsaved edits.
You can visit other pages of the project in between. Before you switch to another branch or project, or close the tab, the Studio asks whether to discard them.

1. Click **Save**.
1. In the **Message** field, enter what changes, and why.
1. Click **Save**.

![The Save dialog, which lists the changed file flows/features.yaml and has a field for the commit message](../images/save-dialog.png)

The Studio writes one commit with the changed files to your branch. `prod` doesn't change before you [publish the branch](../operate/publish.md).

### When somebody else saves the same branch

Without unsaved edits, the canvas shows the newer version within half a minute.

With unsaved edits, your version stays, and a bar above the canvas says who saved and when:

- **See the change** shows what is different, file by file, and the messages of the commits.
- **Take it into my edit** puts your edits on top of the newer version. Nothing is saved yet, so you can look at the result first.

If you save without taking it, files that only one of you changed are no problem. For a file that both changed, the **Save** dialog offers **Merge it into my edit**.

In both cases, changes to different lines are merged. If both sides changed the same lines, resolve the marked places in the YAML view, and then save. **Undo** never goes back behind the newer version, so nobody's work is lost by accident.

## Work faster with the keyboard

To find a page, a node, or an action, press <kbd>Cmd+K</kbd>. The command bar opens. It also finds the [datasets of other projects](../operate/datasets.md#search-all-projects).

![The command bar with the actions for the selected node, most of them with a keyboard shortcut](../images/command-bar.png)

While the canvas has the focus, the following single keys work:

| Key | Action |
| --- | --- |
| <kbd>A</kbd> | Add a transform that reads the selection. In the picker, <kbd>←</kbd> and <kbd>→</kbd> switch between the tabs |
| <kbd>P</kbd> | Preview the rows of the selection |
| <kbd>B</kbd> | Build the selection |
| <kbd>Shift+B</kbd> | Build the selection and everything after it |
| <kbd>D</kbd> | Disable or enable the selection |
| <kbd>N</kbd> | Add a note |
| <kbd>R</kbd> | Find and replace a column |
| <kbd>[</kbd> and <kbd>]</kbd> | Hide or show what is before or after the selection |
| <kbd>Cmd+V</kbd> | Add copied cells as a table, or copied nodes |
| <kbd>F</kbd> | Fit the graph to the window |
| <kbd>Y</kbd> | Show or hide the YAML |
| <kbd>/</kbd> | [Search on the canvas](#search-on-the-canvas) |
| Arrow keys | Move the selection to what a node comes from, to what comes from it, or to a neighbor |
| <kbd>Esc</kbd> | Clear the selection |

## Related pages

- See [Transform data](transform-data.md) to build a `query` transform in the query builder.
- See [Plan and run a build](../operate/builds.md) to run what you edited.
- See the [transform reference](../reference/transforms.md) and the [dataset reference](../reference/datasets.md) for every field.
