---
title: "Scopes"
description: "Every scope with its meaning, the scopes of each preset role, and which scopes depend on the environment."
---

A scope is the permission for one kind of action, such as `flow:write` or `dataset:preview`.
A role is a named set of scopes, and a token carries a list of scopes.
Scope names are stable: new ones are added, and none is renamed.

## Project scopes

| Scope | Allows |
| --- | --- |
| `project:read` | See the project and its settings. |
| `project:update` | Change project settings. |
| `project:delete` | Delete the project. |
| `flow:read` | Read files, the graph, and diffs. |
| `flow:write` | Commit YAML files to branches other than `main`. |
| `code:write` | Commit Python files, notebooks, and dependencies, change the packages of the project, and write the code of `python` transforms. |
| `flow:publish` | Merge a branch into `main`, and approve a branch of somebody else. |
| `flow:run` | Start builds. |
| `run:read` | See runs, plans, and logs. |
| `run:cancel` | Cancel runs. |
| `run:approve` | Approve or reject waiting snapshots. |
| `dataset:read` | See schemas, statistics, correlations, check results, lineage, and the numbers of [reports for viewers](../operate/reports.mdx#decide-who-sees-the-numbers). |
| `dataset:preview` | See rows, also those behind an evaluation, draw charts, run queries, and search for what would change a prediction. |
| `dataset:export` | Download whole snapshots and the results of queries. |
| `model:read` | See model versions, metrics, and explanations, and ask a model about a row that you type or a file that you upload. |
| `model:write` | Write notes, tags, and the card of a model. |
| `model:promote` | Move a model pointer forward or back. |
| `notebook:run` | Open notebook sessions. |
| `trigger:write` | Pause and resume triggers, and make the [addresses](../operate/triggers.md#by-a-call-from-outside) that start them. |
| `connection:read` | See connection names and settings that aren't secret. |
| `connection:use` | Run builds that read or write through connections. |
| `connection:write` | Create and change connections, the language models of the assistant, and their secrets. |
| `assistant:use` | Chat with the assistant, which sends parts of the project to a language model. It gives access to nothing else. |
| `member:read` | See role bindings. |
| `member:write` | Change role bindings. |
| `token:write` | Create and revoke tokens and service accounts. |
| `audit:read` | Read the audit log. |

`code:write` is separate from `flow:write` on purpose. Without code, a flow can only do what the transform types allow. Python code runs on a worker with the access of that worker.

Checking, previewing, or profiling a flow that isn't saved yet takes `flow:write`, as saving it does, because the flow decides what the connections of the project are asked for. Without that scope, you can check and preview what is on a branch.

A flow can hold code in the field `code` of a `python` transform. Changing that code takes `code:write`, and so does checking or previewing code that isn't saved yet. With `flow:write` alone, you can change everything around the code, connect the transform to other datasets, and delete it.

## Organization scopes

These scopes apply to an [organization](../manage/organizations.md) as a whole. Give them on its page, or on the **Access** page for every organization.

| Scope | Allows |
| --- | --- |
| `project:create` | Create projects, and [copy](../concepts/projects.md#copy-a-project) those that you can read. |
| `organization:read` | See the organization, its members, its limits, and what it uses. |
| `organization:update` | Rename the organization and change its members. |

The preset role `organization-member` has the first two. `organization-admin` has all three and every project scope.

## Instance scopes

These scopes apply to the installation, not to one project. Give them on the **Access** page. See [Instance access](../self-hosting/access.md).

| Scope | Allows |
| --- | --- |
| `role:write` | Create and change custom roles. |
| `pool:write` | Name and describe pools. |
| `instance:admin` | Administer the instance, and publish a branch [without the approval](../operate/publish.md#publish-without-an-approval) that it needs. |

## Scopes that depend on the environment

A binding gives a role in all environments, in `prod`, or on branches.
For the following scopes, the environment of the action decides whether a binding counts:

`flow:run`, `run:read`, `run:cancel`, `run:approve`, `dataset:read`, `dataset:preview`, `dataset:export`, `model:read`, `model:promote`, `notebook:run`, and `connection:use`.

Every other scope counts wherever the role is bound. For example, a person with the `developer` role on branches can commit files, because `flow:write` doesn't depend on the environment, but can start builds only on branches.

## Preset roles

| Scope | `viewer` | `analyst` | `developer` | `operator` | `admin` |
| --- | :---: | :---: | :---: | :---: | :---: |
| `project:read` | Yes | Yes | Yes | Yes | Yes |
| `flow:read` | Yes | Yes | Yes | Yes | Yes |
| `run:read` | Yes | Yes | Yes | Yes | Yes |
| `dataset:read` | Yes | Yes | Yes | Yes | Yes |
| `model:read` | Yes | Yes | Yes | Yes | Yes |
| `connection:read` | Yes | Yes | Yes | Yes | Yes |
| `member:read` | Yes | Yes | Yes | Yes | Yes |
| `flow:write` | | Yes | Yes | | Yes |
| `flow:run` | | Yes | Yes | Yes | Yes |
| `model:write` | | Yes | Yes | Yes | Yes |
| `run:cancel` | | Yes | Yes | Yes | Yes |
| `dataset:preview` | | Yes | Yes | Yes | Yes |
| `connection:use` | | Yes | Yes | Yes | Yes |
| `assistant:use` | | Yes | Yes | Yes | Yes |
| `code:write` | | | Yes | | Yes |
| `notebook:run` | | | Yes | | Yes |
| `dataset:export` | | | Yes | | Yes |
| `flow:publish` | | | | Yes | Yes |
| `run:approve` | | | | Yes | Yes |
| `model:promote` | | | | Yes | Yes |
| `trigger:write` | | | | Yes | Yes |
| `project:update` | | | | | Yes |
| `project:delete` | | | | | Yes |
| `connection:write` | | | | | Yes |
| `member:write` | | | | | Yes |
| `token:write` | | | | | Yes |
| `audit:read` | | | | | Yes |

Two more preset roles are meant for the instance:

| Role | Scopes |
| --- | --- |
| `project-creator` | `project:create` |
| `instance-admin` | Every scope, on the instance and in every project |

Whoever signs up without an invitation gets `project-creator`, unless the operator [turns that off](../self-hosting/sign-in.md#decide-who-can-create-projects).

The built-in `trigger` role holds `flow:run` and `connection:use`. The `trigger` service account of each project has it in `prod`.

## Patterns

In a custom role, a scope can be a pattern with `*`. `dataset:*` stands for `dataset:read`, `dataset:preview`, and `dataset:export`, and `*` stands for every scope.

## Related pages

- See [Members and roles](../manage/members.md) to give a role in a project.
- See [Instance access](../self-hosting/access.md) to define custom roles.
- See [Tokens](../manage/tokens.md) to choose the scopes of a token.
