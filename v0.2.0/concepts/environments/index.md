An environment is a set of pointers: for each dataset, it names the current snapshot. Every branch of a project has its own environment, so you can change and build a flow on a branch without touching the data that production reads.

## How branches map to environments

| Branch | Environment | Role |
| --- | --- | --- |
| `main` | `prod` | The published state. Triggers build it, and it's read-only in the Studio. |
| Any other branch | Named after the branch | A place to work. The Studio labels these environments **dev**. |

The switcher in the header of every project page shows the branch and its environment. To change the branch, click the switcher and choose one. To create a branch, click the switcher, and then click **Create branch**.

[![The Branches settings page with the main branch, the first-steps branch, their last commits, and the storage that each one uses](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/branches.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/branches.png>)

## What a branch costs

A new branch starts with the pointers of the branch that it comes from, so it sees the same data right away. When you build on the branch, only the transforms that you changed, and the transforms after them, write new snapshots. Everything else has the same fingerprint as before and is shared.

The **Storage** column on the **Branches** settings page shows what each branch holds on its own.

## What differs between environments

A flow file is the same on every branch until you change it. Three things can differ between `prod` and the branches without a change to the flows:

- **Parameters.** The manifest can override a parameter for `prod` or for `dev`, where `dev` stands for every branch. The churn example trains on a shorter window on branches. See [Use parameters](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/parameters/index.md>).
- **Connections.** Each connection has one binding for `prod` and one for branches. A `warehouse` connection can write to a production bucket in `prod` and to a scratch bucket everywhere else. See [Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/connections/index.md>).
- **Access.** A role can apply to all environments, to `prod` only, or to branches only. See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/members/index.md>).

## From a branch to prod

Work reaches `prod` in one way: you publish a branch. Publishing checks the branch with the connections and parameters of `prod`, runs its flow tests, merges it into `main`, and can build `prod` right away. See [Review and publish a branch](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/publish/index.md>).

## Environments on the command line

On a laptop, a project folder has environments too. Each command takes `--env`, which defaults to `dev`. The pointers of each environment live in the `.datenstrecke` folder of the project.

```bash
datenstrecke build --env prod
```

`--env prod` applies the `prod` overrides of the manifest. Any other name applies the `dev` overrides.

## Delete a branch

To delete a branch and its environment, go to **Settings** \> **Branches** and click **Delete** in the row of the branch.

> [!WARNING]
>
> Deleting a branch removes its unpublished commits and its environment for good. The collector deletes the snapshots that nothing else uses.

## Related pages

- See [Snapshots and builds](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/snapshots/index.md>) for how pointers and fingerprints work.
- See [Review and publish a branch](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/publish/index.md>) to bring a branch to `prod`.
