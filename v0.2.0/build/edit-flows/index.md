The **Flow** page is where you build. It shows the flows of a project as a graph and edits the same YAML files that the command line reads. Every edit on the canvas is an edit to a flow file, so you can switch between the graph and the text at any time.

[![The Flow page: the graph of the churn example on the canvas, the toolbar at the bottom, and the inspector of the selected node on the right](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/flow-canvas.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/flow-canvas.png>)

## Before you begin

Switch to a branch. The `main` branch is read-only, so the Studio asks you to create a branch before you edit. To create one, click the branch switcher in the header, and then click **Create branch**.

## Find your way around

The page has four areas:

- **The header.** It holds the branch switcher, the flow selector, the result of the check, the switch between **Graph** and **YAML**, and the **Save**, **Publish**, and **Build** buttons.
- **The canvas.** It shows the datasets and the transforms of the project, and a line for each input and output of a transform. A frame groups the nodes of one flow.
- **The toolbar.** It floats at the bottom of the canvas and holds the **Add** button, undo and redo, the layout buttons, and the search field.
- **The inspector.** It opens on the right when you select a node, and shows the node as a form.

The top left corner of the canvas shows the state of the last run and, when something has to be built again, how many steps are stale.

The Studio checks the project after every edit, without reading data. The badge in the header reads **Check passed** or shows the number of problems. To see the problems with their file and line, click the badge.

## Read the canvas

The canvas shows two kinds of nodes, and they look different:

- **A dataset** is a square card. Its header has the color of its kind: table, model, or evaluation. The card shows the name, one fact, which is the number of rows, the version, or the main metric, and the state: fresh, stale, the result of the checks, or waiting for an approval. An external dataset also shows its connection.
- **A transform** is a smaller, rounder block in a neutral color. It shows its name, with its type as a caption.

A transform lists its ports as rows, with the inputs on its left edge and the outputs on its right edge. The shape of a port says what it takes: a round port takes a dataset, and a diamond takes a model. A required port without a line stays visible and hollow, so you see what a transform still needs. A transform that only takes `data` and gives `data` lists no ports. Its two ports sit in the middle of its sides. The line of a model is dashed, so you can tell it from the lines that carry rows.

When you zoom out, a node shows only its name, and from further away only the color of its state.

## Add a dataset or a transform

To go on from a dataset, use the plus on its edge:

1. Point to the edge of the dataset where its line starts, and then click the plus. A dataset that nothing reads yet always shows it.

   A placeholder for the new transform appears behind the dataset, with a picker beside it.
2. Choose a transform. The picker offers only the transforms that can read the dataset.

   The Studio creates the transform together with the dataset that it writes, and opens it in the inspector.
3. In the inspector, fill in the form. Required fields are marked with an asterisk.

[![The picker beside the placeholder of a new transform, with the tabs Suggested, Rows, Models, and Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-after.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-after.png>)

To choose the place yourself, drag a line from the plus into empty space. The placeholder follows the pointer, and the picker opens where you let go. The Studio puts the new transform near that place and keeps it clear of the other nodes. When the canvas shows groups, or all flows at once, the Studio chooses the place.

The picker starts with the transforms that usually come next. The other tabs hold the rest: **Rows**, **Models**, and **Connections**. You can also type what you want to do. For example, `join` finds `query` and `sql`.

To add a dataset, or a transform that reads nothing yet, click **Add** on the toolbar. It opens the same picker with **dataset** as one more choice. If a dataset is selected, a new transform reads it.

[![The picker of the Add button, with dataset as the first suggestion](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-node.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-node.png>)

To put a transform in front of an input, point to the line that leads into a transform, and then click the plus on it.

A dataset that is written with the mode `append` or `merge` has no plus, because no transform can read it.

To start from a file instead, drag a data file such as Parquet, CSV, or Excel onto the canvas. The Studio uploads the file and adds a dataset that reads it.

## Change a node

1. On the canvas, click the node.
2. In the inspector, change the node. What the inspector shows depends on the kind of node:

   | Node | The inspector shows |
   | --- | --- |
   | A dataset | **Settings**, with the description, where it lives, and whether it keeps a snapshot. **Schema**, with a description for each column. **Checks**. See [Check your data](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/checks/index.md>). |
   | A transform | **Form**, with its inputs and outputs first, and then the settings of its type. For a `query` or `sql` transform, **Code** shows it as Polars code. A `python` transform opens with its **Code**, which you [edit in place](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/python-steps/index.md#write-the-code-in-the-studio>). |

   Both also have a **YAML** tab with the entry of the node in its file.

   The forms follow from the schema of the file format, so they offer only values that are valid.
3. To rename, duplicate, group, or delete the node, click the **Actions** button at the top of the inspector.

Renaming a dataset changes every input and output that names it. A transform and the datasets that it writes belong together: deleting one deletes the other, and the dialog says what goes along.

## Connect and disconnect nodes

A line on the canvas is an entry in the `inputs` or the `outputs` of a transform.

To connect a dataset to a transform, drag a line from the plus on the edge of the dataset to an input port of the transform. While you drag, the ports of another kind fade, so a dataset doesn't end up on a port that takes a model. You can also drop the line on the transform itself. The dataset then goes to the first free port of its kind. On a `query` or `sql` transform whose `data` port is taken, it becomes a new input with a port named after the dataset. To change the name of that port, use the inspector.

The inspector of a transform lists the same inputs and outputs, so you can also choose the datasets there.

To disconnect a dataset from a transform, click the line between them, and then click **Disconnect**. If the port is required, it stays on the transform, hollow, until it gets a new line. The line from a transform to a dataset that it writes can't be removed on the canvas. To write another dataset, change the name under **Outputs** in the inspector.

## Arrange the canvas

The Studio computes the position of every node from the graph, so a flow file holds no coordinates. To arrange the canvas for yourself, drag a node. It snaps to a grid, and the frame of its flow follows it.

The positions that you choose are kept in your browser, for each project and flow. They aren't saved to the files, so a teammate sees the computed layout.

To go back to the computed layout, click **Tidy up** on the toolbar. To switch between a layout from left to right and one from top to bottom, click the layout button next to it.

## Preview the rows of a dataset

To see the first rows of a dataset before you build it, select it and press <kbd>P</kbd>. The **Preview** panel opens at the bottom of the canvas. With a transform selected, the panel shows the rows that the transform would write. The preview runs the transforms on a sample: at most 100,000 rows of each dataset that they read.

## Edit as YAML

To see the text behind the graph, click **YAML** in the header. The editor completes field names, validates the file against the schema of the file format, and marks problems on the line where they occur.

To edit any file of the project, including Python files and tests, click **Files** in the sidebar.

## Save your edits

Edits stay in your browser until you save them. A build doesn't include unsaved edits.

1. Click **Save**.
2. In the **Message** field, enter what changes, and why.
3. Click **Save**.

[![The Save dialog, which lists the changed file flows/features.yaml and has a field for the commit message](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/save-dialog.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/save-dialog.png>)

The Studio writes one commit with the changed files to your branch. `prod` doesn't change before you [publish the branch](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/publish/index.md>).

If somebody saved a newer version of a file while you edited it, the dialog offers **Merge it into my edit**. If both sides changed the same lines, resolve the marked places in the YAML view, and then save again.

## Work faster with the keyboard

To find a page, a node, or an action, press <kbd>Cmd+K</kbd>. The command bar opens.

[![The command bar with the actions for the selected node, most of them with a keyboard shortcut](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/command-bar.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/command-bar.png>)

While the canvas has the focus, the following single keys work:

| Key | Action |
| --- | --- |
| <kbd>A</kbd> | Add a transform that reads the selection. In the picker, <kbd>←</kbd> and <kbd>→</kbd> switch between the tabs |
| <kbd>P</kbd> | Preview the rows of the selection |
| <kbd>B</kbd> | Build the selection |
| <kbd>F</kbd> | Fit the graph to the window |
| <kbd>Y</kbd> | Show or hide the YAML |
| <kbd>/</kbd> | Search on the canvas by name, column, or type |
| Arrow keys | Move the selection to what a node comes from, to what comes from it, or to a neighbor |
| <kbd>Esc</kbd> | Clear the selection |

## Related pages

- See [Transform data](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/transform-data/index.md>) to build a `query` transform in the query builder.
- See [Plan and run a build](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/builds/index.md>) to run what you edited.
- See the [transform reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/transforms/index.md>) and the [dataset reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/datasets/index.md>) for every field.
