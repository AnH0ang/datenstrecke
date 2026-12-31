---
title: "Organizations"
description: "Projects of a company or a team, with their people, their limits, and what they use."
---

Every project belongs to an organization. An installation for a single company has one, called **Main**, and you can leave it like that.

People, projects, and data of one organization are invisible to every other one:

- [Datasets are shared](../operate/share-data.md) inside of it only.
- When you [add a member](members.md#add-a-member) to a project, you can pick from your organization if you belong to it as a whole.
- Two organizations can have a project with the same name. The key of the second one gets a few letters more, because it's a part of the address.

You can belong to several organizations. If you can create projects in more than one, **New project** asks for it.

## Give somebody a role in the organization

A role in an organization counts in all of its projects, also in those that come later. A role in a [project](members.md) counts there only.

1. In the sidebar of the **Projects** page, click **Organizations**, and then the name of yours.
1. Click **Add member**, enter an email address or the name of a group, and choose a role.

Besides the [preset roles](members.md#preset-roles) of projects, there are two for organizations:

| Role | Can |
| --- | --- |
| `organization-member` | See the organization, its members, and what it uses, and create projects. The creator of a project becomes its `admin`. |
| `organization-admin` | Everything in the organization and in all of its projects |

The last person who can give roles in an organization can't be removed.

## See what is used

The page of an organization shows how much of its limits is used, and for each month what each project took:

| Column | Counts |
| --- | --- |
| **Builds** | How long the steps of builds ran, added up |
| **Previews and checks** | The same for previews, checks, plans, and questions about models |
| **Notebooks** | How long notebook sessions were open |
| **Tokens** | What the [assistant](../build/assistant.mdx) read and wrote |
| **Storage** | The most that snapshots and uploaded files took on a day |

A project that is deleted stays in the months in which it was used.

## Limits

Whoever runs the installation can limit an organization. When a limit is reached, the Studio says which one. Steps that are too many at once wait, and everything else that would go over a limit doesn't start. See [Limits](../self-hosting/several-customers.md#limits).

## Related pages

- See [Members and roles](members.md) for access to a single project.
- See [Scopes](../reference/scopes.md#organization-scopes) for what each role allows.
