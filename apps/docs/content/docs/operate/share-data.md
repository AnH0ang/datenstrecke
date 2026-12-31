---
title: "Share data between projects"
description: "Let another project read a dataset where it is, without a copy. Learn who sees the rows, and what happens when the dataset changes."
---

A dataset belongs to one project. To let another project on the same server work with it, share it.
The other project then reads what `prod` holds, in place and without a copy, and learns about every new snapshot by itself.

Suppose that the project `sales` cleans the orders, and the project `finance` needs them:

```yaml title="sales: flows/orders.yaml"
datasets:
  orders_clean:
    description: One row per order, without tests and cancellations.
    shared: [finance]
```

```yaml title="finance: flows/revenue.yaml"
datasets:
  orders:
    dataset: sales/orders_clean
```

`orders` is a dataset like any other one in `finance`. Transforms, charts, queries, and reports can read it.

## Before you share

:::warning[Sharing gives the rows away]

Whoever can build in the project that you name gets to see **all rows** of the dataset, also people who have no role in your project, and people whose role there counts only on branches. They can work on with them, and share the result with others. Share a dataset that holds only what the others need, and leave out names and addresses.

A role without the right to see rows, such as `viewer`, still sees the statistics of the dataset there. They include the smallest, the largest, and the most frequent values of each column.

:::

So the project that owns the data decides, and nobody else:

- The dataset names the projects in its flow file. It counts once it's on `main`, so it takes somebody with the right to [publish](publish.md). The **Changes** page says which datasets a branch would share, and with whom.
- Other projects can't ask the server what there is. A project sees only the datasets that name it. For any other name it gets the same answer, also if there is no such project.
- When you take a name away again, the project can't read the dataset any more as soon as that is published. What it has built from the rows until then stays there: its snapshots, its models, and files that it has written.

:::warning[Flows can open files on their worker]

These rules hold for the Studio, the API, and the names in flow files. If the installation runs the code of projects in a [jail](../self-hosting/several-customers.md#run-project-code-in-a-jail), Python and SQL in a flow see only the files of their own project and the snapshots that are shared with it. Without the jail, they can open every file that their worker can reach, and the snapshots of other projects are among them.

:::

## Share a dataset

1. Switch to a branch, and click the dataset on the **Flow** page.
1. Under **Shared with**, choose **Some projects**, and add them. **Every project on this server** also counts for projects that somebody creates later.
1. Save, and [publish the branch](publish.md).

Only a table that [keeps a snapshot](../reference/datasets.md#snapshots) can be shared. For a file that is read in place, turn on **Keep a snapshot**.

### Which rows the others get

Suppose that a branch takes the names out of a dataset and shares it. When it's published, `prod` still holds the rows from before. Nobody else gets those:

- A project reads a snapshot only if its definition was on `main` while the dataset was shared with that project. The definition is everything that the rows are made by: the transform, the steps before it, their code, and the default values of parameters.
- Until `prod` has built the new definition, the check of the other project says that the dataset has no snapshot in `prod` yet. So **build `prod` after you have shared a dataset that you also changed**. The **Changes** page reminds you.
- If you share a dataset as it is, the others can read it at once.
- A new definition of a dataset that is shared already stops nobody. Until it's built, the others read on in the snapshot from before.

Only the definition counts. If you have cleaned the source itself, such as a table in a database, build `prod` before you share the dataset.

### The keys of projects

A dataset names the projects by their key, also one that doesn't exist yet or is gone. Whoever has a project with that key can read the dataset, and a project that others read from can give them any rows. So a key that another project names on its `main` is reserved: only an administrator of the instance can create a project with it. Everybody else is told that a project with this key exists already.

When you publish a branch, the Studio tells you which projects in its files don't exist. Correct the name, or take it out.

## Read a dataset of another project

1. Switch to a branch, and add a dataset on the **Flow** page.
1. Under **Where it lives**, choose **In another project**.
1. Under **Dataset**, choose from what others share with your project.

For the builds of your project, this means:

- **It's always `prod`.** Also your branches read the current snapshot in `prod` of the other project, and never one of its branches.
- **It's stale when it changes.** The fingerprint of the snapshot counts. When the other project has a new one, everything that you make from it is stale. When it builds the same again, nothing is.
- **A run reads one snapshot.** If the other project builds while your run is going on, your run reads on in the snapshot that it began with. That one isn't deleted before the run has ended.
- **Nothing is copied.** To keep the rows, turn on **Keep a snapshot**, which is `stored: true`. Then the dataset can also have [checks](../build/checks.md).
- **A trigger can wait for it.** A trigger that [watches data](triggers.md) starts when the other project has a new snapshot.
- **It has an age.** With [`max_age`](datasets.mdx#say-how-old-a-dataset-may-get), you're told when the snapshot of the other project gets too old.

If the other project marks the dataset as [deprecated](datasets.mdx#say-who-answers-for-a-dataset), the check of your project warns.

Two projects can read from each other, but not in a circle: a dataset can't be made of itself. The check finds that, also when the way leads through further projects.

## What others count on

A shared dataset is a promise, as a [certified](publish.md#certified-datasets) one is. A branch that does one of the following needs the approval of a second person before it can be published:

- It removes a column of the dataset, or gives it another type.
- It removes or renames the dataset.
- It takes the dataset away from a project that reads it.

The page of the dataset lists the projects that read it, and under which name. So whoever changes something knows whom to talk to. A project that reads a dataset is visible to the project that owns it for that reason.

| What happens | For the projects that read it |
| --- | --- |
| The project is deleted | Their builds fail. The Studio names them before you delete the project, and the API refuses until you confirm it. |
| The project is [copied](../concepts/projects.md#copy-a-project) | Nothing. The copy shares its own datasets, once it has built them. |
| A project that reads it is copied | The copy can't read it, because its name isn't on the list. The Studio says which datasets that are. |

## On a laptop

Only the server knows the other projects. On a laptop and in CI, `datenstrecke check` warns that it can't check the columns, and a build of what reads the dataset stops with an error. [Flow tests](../build/flow-tests.md) work, because they bring their own rows.

## Related pages

- See the [dataset reference](../reference/datasets.md#datasets-of-other-projects) for the fields.
- See [Review and publish a branch](publish.md) for the approval of a second person.
- See [Members and roles](../manage/members.md) for who can do what in a project.
