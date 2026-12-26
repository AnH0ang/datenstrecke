---
title: "Edit a flow"
description: "Add, connect, and change nodes on the canvas, in forms, or as YAML, and save your edits as a commit."
---

The **Flow** page is where you build.
It shows the flows of a project as a graph and edits the same YAML files that the command line reads.
Every edit on the canvas is an edit to a flow file, so you can switch between the graph and the text at any time.

![The Flow page: the graph of the churn example on the canvas, the toolbar at the bottom, and the inspector of the selected features node on the right](../images/flow-canvas.png)

## Before you begin

Switch to a branch. The `main` branch is read-only, so the Studio asks you to create a branch before you edit.
To create one, click the branch switcher in the header, and then click **Create branch**.

## Find your way around

The page has four areas:

- **The header.** It holds the branch switcher, the flow selector, the result of the check, the switch between **Graph** and **YAML**, and the **Save**, **Publish**, and **Build** buttons.
- **The canvas.** It shows each node as a card and each reference as a line. A frame groups the nodes of one flow. The dot on a card shows the state of the node.
- **The toolbar.** It floats at the bottom of the canvas and holds **Add node**, undo and redo, the layout buttons, and the search field.
- **The inspector.** It opens on the right when you select a node, and shows the node as a form.

The Studio checks the project after every edit, without reading data. The badge in the header reads **Check passed** or shows the number of problems. To see the problems with their file and line, click the badge.

## Add a node

1. On the toolbar, click **Add node**.
1. Choose a node type, such as **query**.

    The Studio adds the node with a name of its own and opens it in the inspector.

1. In the inspector, fill in the form. Required fields are marked with an asterisk.
1. Optional: To give the node another name, click the **Actions** button at the top of the inspector, and then click **Rename**.

![The Add node menu, which lists the node types source, query, sql, python, split, train, predict, evaluate, and sink](../images/add-node.png)

To add a node that reads an existing node, select the existing node first, and then add the new one. The Studio fills in the input.
To add a node between two connected nodes, point to the line between them and click the button that appears on it.

To start from a file instead, drag a data file such as Parquet, CSV, or Excel onto the canvas. The Studio uploads the file and adds a `source` node that reads it.

## Change a node

1. On the canvas, click the node.
1. In the inspector, use the tabs to change the node:

    | Tab | Shows |
    | --- | --- |
    | **Form** | The fields of the node type. The form follows from the schema of the type, so it offers only values that are valid. |
    | **Schema** | The columns and types of the output, which the check derives without reading data. Add a description to a column here. |
    | **Checks** | The assertions on the output and their last results. See [Check your data](checks.md). |
    | **YAML** | The node as it's written in the flow file. |
    | **Code** | The node as Polars code, for `query` and `sql` nodes. |

1. To rename, duplicate, group, or delete the node, click the **Actions** button at the top of the inspector.

Renaming a node changes every reference to it in the project.

## Connect and disconnect nodes

A line on the canvas is a reference in a file.
To connect two nodes, choose the upstream node in a field of the downstream node, such as **Input**, or drag from the handle of one card to another card.
To disconnect them, select the line and delete it. If the target needs an input, its form asks for a new one.

## Arrange the canvas

The Studio computes the position of every node from the graph, so a flow file holds no coordinates.
To arrange the canvas for yourself, drag a node. It snaps to a grid, and the frame of its flow follows it.

The positions that you choose are kept in your browser, for each project and flow. They aren't saved to the files, so a teammate sees the computed layout.

To go back to the computed layout, click **Tidy up** on the toolbar. To switch between a layout from left to right and one from top to bottom, click the layout button next to it.

## Preview the rows of a node

To see the first rows of a node before you build it, select the node and press <kbd>P</kbd>. The **Preview** panel opens at the bottom of the canvas.
The preview runs the node on a sample: at most 100,000 rows of each input.

## Edit as YAML

To see the text behind the graph, click **YAML** in the header.
The editor completes field names, validates the file against the schema of the node types, and marks problems on the line where they occur.

To edit any file of the project, including Python steps and tests, click **Files** in the sidebar.

## Save your edits

Edits stay in your browser until you save them. A build doesn't include unsaved edits.

1. Click **Save**.
1. In the **Message** field, enter what changes, and why.
1. Click **Save**.

![The Save dialog, which lists the changed file flows/features.yaml and has a field for the commit message](../images/save-dialog.png)

The Studio writes one commit with the changed files to your branch. `prod` doesn't change before you [publish the branch](../operate/publish.md).

If somebody saved a newer version of a file while you edited it, the dialog offers **Merge it into my edit**. If both sides changed the same lines, resolve the marked places in the YAML view, and then save again.

## Work faster with the keyboard

To find a page, a node, or an action, press <kbd>Cmd+K</kbd>. The command bar opens.

![The command bar with actions for the selected node, for the flow, and for the view, each with its keyboard shortcut](../images/command-bar.png)

While the canvas has the focus, the following single keys work:

| Key | Action |
| --- | --- |
| <kbd>A</kbd> | Add a node after the selection |
| <kbd>P</kbd> | Preview the rows of the selection |
| <kbd>B</kbd> | Build the selection |
| <kbd>F</kbd> | Fit the graph to the window |
| <kbd>Y</kbd> | Show or hide the YAML |
| <kbd>/</kbd> | Search on the canvas by name, column, or type |
| Arrow keys | Move the selection to an input, a consumer, or a neighbor |
| <kbd>Esc</kbd> | Clear the selection |

## Related pages

- See [Transform data](transform-data.md) to build a `query` node step by step.
- See [Plan and run a build](../operate/builds.md) to run what you edited.
- See the [node reference](../reference/nodes.md) for every field of every node type.
