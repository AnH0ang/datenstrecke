---
title: "Connect a git host"
description: "Keep the branches of a project the same as in a repository on GitHub, GitLab, or Gitea, in both directions, and show the check on pull requests."
---

Every project is a git repository on the server.
You can connect it to a repository on a git host, so that both have the same branches. People then work in the Studio, in an editor, or on the git host, and review where the rest of your code is reviewed.

## Connect a repository

1. On the git host, create an empty repository, or use the one that the project was [created from](../concepts/projects.md#create-a-project).
1. On the git host, create an [access token](#access-token) for it.
1. In the Studio, go to **Settings** > **General**.
1. Under **Git host**, enter the `https` address of the repository and the token.
1. Keep **Take over what changes there** selected to work in both directions. Without it, the project only sends its branches after a publish.
1. Click **Save**.

The project then sends its branches and takes over what the repository has. A repository with files of its own that has nothing to do with the project is left alone.

You need the `project:update` scope, which the `admin` role has.

### Access token

Give the token access to this one repository only:

| Git host | Token | Permissions |
| --- | --- | --- |
| GitHub | [Fine-grained personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) | **Contents**: read and write. **Commit statuses**: read and write. |
| GitLab | [Project access token](https://docs.gitlab.com/user/project/settings/project_access_tokens/) with the role **Developer**, or **Maintainer** if `main` is protected | The scopes `api` and `write_repository`. |
| Gitea, Forgejo | [Access token](https://docs.gitea.com/development/api-usage) | **repository**: read and write. |

To send files below `.github/workflows` to GitHub, the token needs **Workflows**: read and write as well.

## What happens to a branch

The server looks at the git host every two minutes, and right after each commit in the Studio. To look at once, click **Compare now** in the settings. The server asks the git host and never the other way around, so it also works behind a firewall.

| On the git host | In the project |
| --- | --- |
| A new branch | A branch with its own environment, which starts with the snapshots of `prod`. Older branches stay on the git host until somebody commits to them again, and so do branches that have nothing to do with `main`, such as `gh-pages`. A branch counts as older after 30 days. |
| New commits on a branch | The same commits. |
| New commits on `main`, such as a merged pull request | The same commits, once they have [passed the check](#merge-on-the-git-host). |
| A deleted branch | The branch and its environment are deleted, unless it has commits that the git host never had. |

What changes in the project goes to the git host the same way.

If a branch gets commits on both sides, they're merged. If both sides changed the same lines, nothing is overwritten. The branch stays as it is on each side, and its **Changes** page says so:

1. Open the branch and go to **Changes**.
1. In each file, keep what is right, and remove the lines with `<<<<<<<`, `=======`, and `>>>>>>>`.
1. Click **Update with this**. The git host gets the result.

**Settings** > **General** lists every branch that isn't the same on both sides, with the reason. If the git host refuses a branch, such as a protected one, let the token push to it, or change the branch by a pull request.

## Checks on pull requests

The project checks each new commit of a branch as if the branch was on `main`: with the connections of `prod`, with its flow tests, and for what [others count on](../operate/publish.md#certified-datasets). The result is a commit status with the name `datenstrecke`, so the git host shows it on the pull request, with a link to the **Changes** page.

To open a pull request, click **Open a pull request** on the **Changes** page.

To let nobody merge without the check, require the status `datenstrecke` for `main` on the git host: in a [ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) on GitHub, with **Pipelines must succeed** on GitLab, or in the branch protection on Gitea and Forgejo.

The kind of the git host follows from its address. For one with an address of your own, choose it under **Checks on pull requests**. Choose **None** to send no results.

## Merge on the git host

A commit on `main` of the git host has to pass what a [publish](../operate/publish.md) has to pass. Then `main` of the project moves on, the [triggers](../operate/triggers.md) follow the new manifest, and the audit log gets an entry `remote_take`. It doesn't start a build. To bring `prod` up to date, build it or let a trigger do it.

If the commit doesn't pass, `prod` stays as it is. To go on:

- Correct the mistake on the git host, or
- open a branch in the Studio, click **Merge it into this branch** on its **Changes** page, correct it there, and publish the branch.

If the manifest asks for [a second person](../operate/publish.md#ask-for-a-second-person) with `review.publish`, no commit reaches `main` from the git host. An approval there doesn't count here, because the project can't tell who gave it. Publish in the Studio, or turn the rule off and ask for reviews on the git host instead.

:::warning[Whoever can push there can change prod]

With **Take over what changes there**, everybody who can write to the repository can run code on your workers, and can change `prod` through its `main` branch. Their role in the project doesn't matter. Protect `main` on the git host, and give access to the repository as carefully as to the project.

Git believes the name and the address in a commit. So a commit from the git host can carry the address of somebody else.

:::

Whoever can read the repository sees the name and the email address of everybody with a commit. For a commit of a service account, that's the person who made its token.

## Disconnect

Clear the address and click **Save**. Both sides keep their branches. A new address starts from the beginning, so nothing is deleted because it's missing there.

## Related pages

- See [Publish a branch](../operate/publish.md) for the way through the Studio.
- See [Branches and environments](../concepts/environments.md) for what a branch has of its own.
- See [`datenstrecke push`](../reference/cli.md) to send files from a folder without a git host.
