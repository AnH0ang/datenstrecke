---
title: "Review and publish a branch"
description: "See what a branch changes, what publishing it causes in prod, and merge it into main."
---

Work reaches production in one way: you publish a branch.
Publishing merges the branch into `main`, and the `prod` environment follows `main`.
Before it does, the **Changes** page shows what the branch changes and what the next build of `prod` does because of it.

## Review the changes

1. Switch to the branch.
1. Click **Changes** in the sidebar, or click **Publish** on the **Flow** page.

![The Changes page for the first-steps branch: a diff of flows/features.yaml on the left, the checks before publishing and the plan for prod on the right](../images/changes.png)

The **What changes** section has three views:

| View | Shows |
| --- | --- |
| **Text** | The names of the changed datasets and transforms, followed by the diff of each changed file. |
| **Graph** | The changed datasets and transforms on the graph of the project. |
| **Commits** | The commits of the branch that `main` doesn't have. To undo a commit, click **Revert** next to it. |

The **What changes in the data** section compares the tables of the branch with the ones of `prod`: their rows, their columns, and, with a click, their values. See [Compare data](compare-data.md#compare-a-branch-with-prod).

The **Plan for prod** section says what the next build of `prod` does with each dataset after the merge:

| Line | Meaning |
| --- | --- |
| **Builds** | A transform runs and writes a new snapshot. |
| **Takes from the branch** | The branch has built the same already. Nothing is computed again. |
| **Has already** | `prod` built the snapshot itself, or another branch did, and it isn't the current one. In brackets is what it still needs, such as `waits for an approval`. |
| **Stays as it is** | The current snapshot fits. |
| **Keeps** | It's rebuilt only on request, such as a model, or its transform is disabled. |

### Columns that go away

If the branch removes a column, or gives it another type, the section **Columns that go away or change their type** names it, with the transforms, the checks, and the [reports](reports.mdx) that use it in `prod` today:

| Badge | Meaning |
| --- | --- |
| **Adapted** | It no longer uses the column on this branch. |
| **Still uses it** | It still names the column, or it is a transform with a model that was trained with it. |
| **Learns without it** | The next training has one column less. The model of `prod` goes on expecting the column until then, because a model learns again only on request. |
| **Look at its code** | The transform runs Python code, and nobody can tell from here whether it uses the column. |
| **Gone** | The branch removes it as well. |

The section also names the datasets that lose the column along with the first one, and the ones that are written to a connection. Who reads those outside of datenstrecke isn't known.

For most datasets, this is a hint and doesn't stop you from publishing. Two cases do:

- A report still names a column that is gone. That is an error of the check.
- The dataset, or one that loses the column along with it, is [certified](#certified-datasets) or [shared with other projects](#shared-datasets). The column then has the badge **Needs an approval**.

To compare the columns, you need `dataset:read` in `prod`.

### Certified datasets

A dataset with the label [**Certified**](datasets.mdx#say-who-answers-for-a-dataset) is a promise to the people who read it. A branch that breaks the promise needs the [approval](#approve-a-branch) of somebody who has no commit on it, also in a project that doesn't ask for a second person otherwise:

| The branch | Needs an approval |
| --- | --- |
| Removes a column, or gives it another name | Yes. Whoever reads the old name finds nothing. |
| Gives a column another type | Yes |
| Removes the dataset, or gives it another name | Yes |
| Adds a column | No |
| Changes values, but no column | No. Look at [the rows that differ](compare-data.md#compare-a-branch-with-prod). |

The label on `main` counts, so a branch can't take it away for itself first. To take it away, publish that alone. It needs no approval, and it shows up in the history of `main` for everybody.
The columns are compared with the connections and the parameters of `prod`. It doesn't matter how the branch changes them: also a change to a transform or a source further up counts.

What Python code returns is known only after a build. If the branch changes such code above a certified dataset, build the branch before you publish it. Otherwise nobody can tell whether a column goes away, and the branch needs an approval as well.

The section **Review** says what is taken away. A project without certified and shared datasets sees nothing of this.

### Shared datasets

A dataset that is [shared with other projects](share-data.md) keeps its columns in the same way, whether it's certified or not. Whoever wants to change it sees which projects read it.
A branch also needs an approval if a project that reads a dataset today could no longer do that.

Sharing a dataset with another project needs no approval. The section **Before publishing** says so, because whoever can build in that project gets to see the rows.

## What must pass before publishing

The **Before publishing** section shows three conditions, and whether [columns go away](#columns-that-go-away). The server tests the conditions again when you publish, so they also hold for a call of the HTTP API:

- **The check passes with the settings of `prod`.** The branch is checked with the connections and the parameters of `prod`, without reading data. A dataset that is read from a connection that has no binding in `prod` fails here. For a dataset that a transform writes to such a connection, the check warns, and the build of `prod` fails when it gets there.
- **The flow tests pass.** They run with the parameters of the branch. A branch without tests passes. See [Test a flow](../build/flow-tests.md).
- **The branch is up to date with `main`.** If `main` has newer commits, click **Update from main**. If both sides changed the same lines, the page shows the conflict. Keep what is right, remove the conflict markers, and click **Update with this**.

If the project [asks for a second person](#ask-for-a-second-person), or if a [certified](#certified-datasets) or [shared](#shared-datasets) dataset loses a column, an approval is needed as well.

The section also names each [report that goes out by email](reports.mdx#send-a-report-by-email) to somebody who doesn't get it yet. That doesn't stop you, but whoever gets it sees its numbers.

## Ask for a review

Somebody else can look at a branch before you publish it, also if no rule asks for that:

1. On the **Changes** page of the branch, under **Review**, click **Ask for a review**.
1. Choose a person. The list has everybody with a role in the project who may publish it and has no commit on the branch.
1. Optional: Enter a message, such as what to look at first.
1. Click **Ask**.

The person finds the branch in their [inbox](approvals.md#decide-in-the-inbox). If the installation has a [mail server](../self-hosting/configuration.md#email), they get an email with a link as well. Your message is only in the Studio, not in the email.

They answer on the same page:

- **Approve** says that the branch can be published as it is.
- **Ask for changes** needs a comment that says what has to be different. It takes back what the same person approved before. You find it in your inbox, until the branch has a new commit.

After you have changed the branch, ask them once more. To take a request back, click the cross beside the name. Publishing or deleting the branch ends all requests.

Unless the project asks for [a second person](#ask-for-a-second-person), you can publish without waiting for an answer.

## Ask for a second person

A project can ask that nobody publishes alone. Every branch then needs the approval of a person who has no commit on it, and not only one that takes something away from a [certified dataset](#certified-datasets).

To turn this on:

1. Switch to a branch, and go to **Settings** > **Branches**.
1. Under **A second person**, turn on **Publishing a branch**.
1. Click **Save**, and then publish the branch.

The setting is a part of the [manifest](../reference/manifest.md#review), and the one on `main` counts. A branch that turns it off therefore needs an approval itself.

:::note

An approval comes from a second account, and datenstrecke can't tell whether that's a second person. If the installation has a mail server, whoever adds members, such as an `admin` of the project, can also [invite](../manage/members.md#invite-somebody-without-an-account) another email address of their own. The [audit log](../manage/audit-log.md) shows who added which address, and which account approved.

:::

### Approve a branch

1. Switch to the branch, and click **Changes** in the sidebar.
1. Look at what the branch changes.
1. Optional: Under **Review**, enter a comment.
1. Click **Approve**.

![The Changes page of a branch that waits for an approval, with the Review section between the conditions and the plan for prod: a comment and the button Approve](../images/branch-review.png)

Whoever has the `flow:publish` scope can approve, and publish afterwards. The preset roles `operator` and `admin` have it. A service account can't approve.

An approval counts for the commit that you looked at. After a newer commit, the branch needs a new one. That includes an update from `main`, and whoever clicks **Update from main** has a commit on the branch.
Who has a commit is told by the email address of the commit.

A [service account](../manage/members.md#service-accounts) has no address. Its commits name the person who made its token as their committer, and that person counts as an author, also after the token is revoked. So nobody can approve alone what they committed with a token of their own.

If a commit names no person, nobody can approve the branch. That's the case if it came with a service token that is older than this record, or from an account without an email address. Make a new token, and bring the changes onto a new branch.

### Publish without an approval

At least two people have to hold the `flow:publish` scope. If the other one is away, or if you are the only person on the instance, an administrator of the instance can go on alone:

1. On the **Changes** page, select **Publish without a review**.
1. Click **Publish to prod**.

This also works when a certified dataset loses a column. It takes the `instance:admin` scope. The administrator of a project can't do it. The [audit log](../manage/audit-log.md) records each approval, and each publish without one.

## Publish

1. Optional: Under **Describe it**, enter a title and a description. The title becomes the message of the merge. If a language model is connected, **Draft it** [writes both](../build/assistant.mdx#describe-a-branch-before-you-publish-it) for you to correct.
1. Optional: To publish without building, clear the **Build prod right after publishing** checkbox.
1. Click **Publish to prod**.
1. In the dialog, click **Publish**.

Publishing does the following:

1. Merges the branch into `main`.
1. Updates the schedules of the [triggers](triggers.md) to match the manifest on `main`.
1. Sends the branches to the [git host](../manage/git-host.md), if the project has one.
1. Starts a build of everything that is stale in `prod`, unless you cleared the checkbox.

The build of `prod` reuses every snapshot that the branch already built with the same fingerprint. A transform runs again only where `prod` differs from the branch, such as a parameter with another value or a connection with another binding.

You need the `flow:publish` scope. To build `prod` right away, you also need `flow:run` and `connection:use` in `prod`.

## Mirror the project to a git host

A project can have the same branches as a repository on GitHub, GitLab, or another git host. Then you can also review and merge there. See [Connect a git host](../manage/git-host.md).

## Delete a branch after publishing

A published branch has nothing left that `main` doesn't have.
To delete it, click **Delete branch** on the **Changes** page, or go to **Settings** > **Branches**.

## Related pages

- See [Branches and environments](../concepts/environments.md) for how `prod` and branches differ.
- See [Approve a snapshot](approvals.md) to let a person decide before data reaches `prod`.
- See the [`review` field](../reference/manifest.md#review) of the manifest for the settings that ask for a second person.
- See [Members and roles](../manage/members.md) to separate who builds from who publishes.
