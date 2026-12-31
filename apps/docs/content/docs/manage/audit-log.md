---
title: "Audit log"
description: "See who changed, previewed, exported, approved, or promoted what in a project."
---

The audit log of a project records every change and every access to data.
Entries are never changed, and each one keeps the names of what it's about, so an entry outlives a deleted branch or member.

![The Audit log settings page with one row per entry: time, person, operation, environment, target, and outcome](../images/audit-log.png)

## What is recorded

The log holds an entry for the following events:

- Every change: commits, publishes, settings, connections, members, and tokens. For a member, the target says who got which role, and whether the link of an invitation was shown
- Every preview of rows, every chart, every query, and every export of a snapshot
- Every [report that went out by email](../operate/reports.mdx#send-a-report-by-email), with the channel and the datasets in it
- Every approval and rejection, of a snapshot and of a branch, and every publish without the review that the project asks for
- Every pointer that moved, such as a new current snapshot or a promoted model
- Every sign-in, every invitation that somebody accepted, every changed password, every change to a second factor, and what ended when the owner of an account first arrived, in the log of the instance

Each entry has the following fields:

| Column | Holds |
| --- | --- |
| **Time** | When it happened. |
| **Who** | The person or the service account, and the token if one was used. |
| **What** | The operation and the scope that it needed. |
| **Environment** | The environment that it applied to. |
| **Target** | What it was about, such as a dataset with its fingerprint. |
| **Outcome** | Whether it was allowed. A denied attempt is recorded too. |

## Read the log

1. Go to **Settings** > **Audit log**.
1. To find entries, enter a person, an operation, or a target in the search field.
1. To see earlier entries, click **Show older entries**.

To keep the log in another system, click **Export as JSON lines**. The file has one JSON document per entry.

You need the `audit:read` scope. The preset `admin` role has it.

## The log of the instance

An instance administrator sees the entries of all projects, and events that belong to no project, on the **System** page. See [Instance access](../self-hosting/access.md).

## Related pages

- See [Members and roles](members.md) to decide who can read the log.
- See [Look at datasets](../operate/datasets.mdx#who-can-see-what) for the scopes that guard rows.
