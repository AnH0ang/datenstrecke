---
title: "Build with the assistant"
description: "Connect a language model of your choice, and let it explain a flow or change it for you on the canvas."
---

The assistant is a chat beside the canvas. You describe what a flow should do, and it adds, changes, and connects datasets and transforms while you watch.
It uses a language model that you connect yourself, from a provider or on a server of your own.

![The Flow page with the assistant on the right: a question, the steps of the answer, and a list of the changes with an Undo button](../images/assistant.png)

## Before you begin

- To chat, you need the `assistant:use` scope. The roles `analyst`, `developer`, `operator`, and `admin` have it.
- To connect a model, you need `connection:write`, which `admin` has.

## Connect a model

1. Go to **Settings** > **Assistant**.
1. Click **Connect a model**.
1. Choose a type:

    | Type | For |
    | --- | --- |
    | **OpenAI-compatible** | OpenAI, and every server with the Chat Completions API of OpenAI, such as Azure, OpenRouter, Ollama, or vLLM. |
    | **Anthropic** | Claude, at the API of Anthropic. |

1. Enter a name, the address, the model, and the API key. The API server of datenstrecke has to reach the address. It runs in a container, so `localhost` is not your machine. With Docker Desktop, a model that runs beside the installation is at `http://host.docker.internal`, such as `http://host.docker.internal:11434/v1` for Ollama.
1. Decide whether the model [may see rows](#what-the-model-sees).
1. Click **Save and test**.

The test asks the model to use a tool, because the assistant can't work without that. If the test fails, the table says why.
How good the answers are depends on the model. Small models often use tools in the wrong way.

A project can have several models. You choose one below the message field.

## Ask for a change

1. Switch to a branch, and open the flow.
1. Click the **Assistant** button in the header, or press <kbd>I</kbd> while the canvas has the focus.
1. Describe what you want, and press <kbd>Enter</kbd>. To name a dataset or a transform, type `@` and choose it. What you select on the canvas goes along with the message.

The assistant looks at the flow and at the columns, edits, and checks the result. If the check finds a problem, it tries to repair it.
The list of changes at the end shows what is different. The same nodes are marked on the canvas until your next message.

Before Python code of the model gets into a flow, the assistant shows it and asks you, because every check runs the code of a flow on a worker. You need `code:write` for it, as you do for code of your own.

Nothing is saved. The edits are in your browser, like your own:

- To take back everything that an answer did, click **Undo** in its list of changes. If you edited or saved the flow after that, undo single steps on the canvas instead.
- To keep the changes, click **Save**. The assistant can't save, build, or publish.

To let it only answer questions, switch from **Build** to **Ask**. On `main` it can only answer.

The conversation stays until you click **New chat**, which deletes it. Only you can read it.

## What the model sees

The assistant sends what a question needs to the address of the model:

- Your messages.
- Names, columns, types, descriptions, and the YAML of flows, with the values that you typed there.
- The problems that the check finds, and counts such as the number of missing values.
- The names of connections, and of the files and tables in them. Never their secrets.

Rows, and values such as the smallest and the largest one, are sent only if **It may see rows** is on for the model, and if you have `dataset:preview` yourself.

The assistant works with your permissions. It can't do or read anything that you couldn't, and what it asks the API for is in the [audit log](../manage/audit-log.md) under your name.

!!! warning

    A language model can be wrong, and text in your data can mislead it. Read the changes before you save them.

## Related pages

- See the [MCP server](../reference/mcp.md) to let an agent such as Claude Code work on a project.
- See [Configuration](../self-hosting/configuration.md#assistant) to limit where models may be.
