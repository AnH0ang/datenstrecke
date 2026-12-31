---
title: "Usage data"
description: "Follow how people use your installation with a PostHog project of your own: events, errors, recordings, feature flags, and surveys, from people who agree."
---

datenstrecke can send to [PostHog](https://posthog.com) how people use your installation.
You see which parts they use, where they get stuck, and which errors they meet.

This is off until you name a project of PostHog. The data then goes to that project of yours, and to nobody else. The makers of datenstrecke get none of it.

:::warning

You decide what is collected about your people, so you are the one who has to tell them. In the EU, you usually also need an agreement on data processing with PostHog, and a mention in your [privacy policy](configuration.md#imprint-and-privacy-policy). This page is no legal advice.

:::

## Turn it on

1. In PostHog, create a project and copy its token from **Settings** > **Project**. It starts with `phc_`. It's no secret, because every browser gets it.
1. Name the project:

    ```bash title=".env" tab="Docker Compose"
    DATENSTRECKE_POSTHOG_TOKEN=phc_...
    ```

    ```yaml title="values.yaml" tab="Kubernetes"
    config:
      DATENSTRECKE_POSTHOG_TOKEN: phc_...
    ```

1. If the project isn't in the EU region of PostHog, also set `DATENSTRECKE_POSTHOG_HOST`. For the US region, it's `https://us.i.posthog.com`.
1. Apply the change, and open the Studio. It asks you whether you agree.
1. In the settings of the project in PostHog, turn on what you want to use, such as session replay. The Studio only records if both sides allow it.

## Who is asked

The Studio asks each person once, after the sign-in. Until they answer, and after a no, nothing is sent and nothing is stored in their browser. That holds for the Studio, the API, and the workers.

The answer belongs to the account, so it counts in every browser and for the command line. People change it on the **Account** page under **Usage data**. The [audit log](access.md) keeps each answer as `usage_answer`, with the target `allowed` or `refused`.

Someone who takes back their yes isn't followed any longer. Their last clicks before that can still arrive, and what PostHog already has stays there. To delete it, search for the person in PostHog and delete them with their events.

## What is sent

About the person: the ID of the account, the email address, and the name. PostHog also sees what every website sees, such as the address and the browser. Its projects in the EU region discard the address by default, but keep the city and the country that it stands for.

| What | Holds |
| --- | --- |
| Pages | The kind of page, such as `/projects/$project/datasets/$node`. |
| Clicks | The element, and its text if it's one of the Studio, such as **Save**. |
| Operations | An event for every operation in the audit log, such as `project_create`, `run_create`, or `model_pointer_move`. It says how it ended, and whether it came from the Studio or with a token. |
| Runs | `run_finish`, when a run ends that the person started: its status, its duration, the number of steps and of trained models, and `prod` or `dev`. |
| Errors | The kind of error and where in the code it happened, from the Studio and the API. |
| Recordings | The layout of the page, with clicks and movements. Every text and every input is replaced by asterisks. Pictures and notebooks are left out. |
| Surveys | What the person answers. |

None of these holds a value of your data, SQL, the text of an error, or the name of a project, a dataset, a branch, or anything else in a project. The answer to a survey is sent as the person writes it.

## Feature flags

A flag turns a part of the Studio on for some people. You need one only if you change the code of the Studio:

```tsx
import { useFlag } from "@/shared/usage";

const compact = useFlag("compact-tables", false);
```

The second argument is what everybody gets whom PostHog doesn't know: people who haven't agreed, and installations without PostHog. So a flag can hide something, but it protects nothing. Permissions are a matter of [roles](access.md).

To compare two variants, create an experiment in PostHog and read its flag in the same way, with the name of a variant as the second argument.

## Surveys

Create a survey of the type **Popover** in PostHog. It shows up in the Studio, without a change to the code.

You can limit a survey to a page. Its condition is compared with the real address in the browser of the person, not with the pattern that the events have.

## If data is missing

- **No event at all:** many ad blockers stop requests to PostHog. A [reverse proxy](https://posthog.com/docs/advanced/proxy) on a domain of yours avoids that. Set `DATENSTRECKE_POSTHOG_HOST` to its address.
- **No recordings:** look at whether session replay is on in the settings of the project, and at its limits and conditions.
- **Errors of the Studio show code that nobody can read:** PostHog loads the source maps from your installation, so it must reach the address of the Studio from the internet.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_POSTHOG_TOKEN` | | The token of a project of PostHog. Without it, nobody is asked and nothing is sent. |
| `DATENSTRECKE_POSTHOG_HOST` | `https://eu.i.posthog.com` | Where the project is. |
