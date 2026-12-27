Work reaches production in one way: you publish a branch. Publishing merges the branch into `main`, and the `prod` environment follows `main`. Before it does, the **Changes** page shows what the branch changes and what the next build of `prod` does because of it.

## Review the changes

1. Switch to the branch.
2. Click **Changes** in the sidebar, or click **Publish** on the **Flow** page.

[![The Changes page for the first-steps branch: a diff of flows/features.yaml on the left, the checks before publishing and the plan for prod on the right](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/changes.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/changes.png>)

The **What changes** section has three views:

| View | Shows |
| --- | --- |
| **Text** | The names of the changed datasets and transforms, followed by the diff of each changed file. |
| **Graph** | The changed datasets and transforms on the graph of the project. |
| **Commits** | The commits of the branch that `main` doesn't have. To undo a commit, click **Revert** next to it. |

The **Plan for prod** section lists the steps that the next build of `prod` runs after the merge, the steps whose snapshots it takes from the branch because their fingerprint is the same, and the steps that stay as they are.

## What must pass before publishing

The **Before publishing** section shows three conditions. The server tests them again when you publish, so they also hold for a call of the HTTP API:

- **The check passes with the settings of `prod`.** The branch is checked with the connections and the parameters of `prod`, without reading data. A dataset that is read from a connection that has no binding in `prod` fails here. For a dataset that a transform writes to such a connection, the check warns, and the build of `prod` fails when it gets there.
- **The flow tests pass.** They run with the parameters of the branch. A branch without tests passes. See [Test a flow](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/flow-tests/index.md>).
- **The branch is up to date with `main`.** If `main` has newer commits, click **Update from main**. If both sides changed the same lines, the page shows the conflict. Keep what is right, remove the conflict markers, and click **Update with this**.

## Publish

1. Optional: Under **Describe it**, enter a title and a description. The title becomes the message of the merge.
2. Optional: To publish without building, clear the **Build prod right after publishing** checkbox.
3. Click **Publish to prod**.
4. In the dialog, click **Publish**.

Publishing does the following:

1. Merges the branch into `main`.
2. Updates the schedules of the [triggers](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/triggers/index.md>) to match the manifest on `main`.
3. Pushes the branches to the git remote, if the project has one.
4. Starts a build of everything that is stale in `prod`, unless you cleared the checkbox.

The build of `prod` reuses every snapshot that the branch already built with the same fingerprint. A transform runs again only where `prod` differs from the branch, such as a parameter with another value or a connection with another binding.

You need the `flow:publish` scope. To build `prod` right away, you also need `flow:run` and `connection:use` in `prod`.

## Mirror the project to a git host

A project can push its branches to a repository on a git host, such as GitHub.

1. Go to **Settings** \> **General**.
2. Under **Git remote**, enter the address of the repository and, for a private repository, an access token.
3. Click **Save**.

Every publish then pushes the branches. To push at once, click **Push now**. A push that fails is shown on this page and doesn't stop a publish.

## Delete a branch after publishing

A published branch has nothing left that `main` doesn't have. To delete it, click **Delete branch** on the **Changes** page, or go to **Settings** \> **Branches**.

## Related pages

- See [Branches and environments](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/environments/index.md>) for how `prod` and branches differ.
- See [Approve a snapshot](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/approvals/index.md>) to let a person decide before data reaches `prod`.
- See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/members/index.md>) to separate who builds from who publishes.
