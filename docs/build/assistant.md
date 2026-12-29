---
title: "Build with the assistant"
description: "Connect a language model of your choice, and let it explain a flow or a failed run, write descriptions, or change the flow for you on the canvas."
---

The assistant is a chat beside the canvas. You describe what a flow should do, and it adds, changes, and connects datasets and transforms while you watch.
It also says why a build failed, and writes the descriptions that are missing.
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
- To see what they do to the data, click [**Try it on this branch**](#try-a-change-on-the-branch).
- To keep the changes without building them, click **Save**.

The assistant can't save, build, or publish. That always takes a click of yours.

To let it only answer questions, switch from **Build** to **Ask**. On `main` it can only answer.

## Try a change on the branch

A flow without a problem can still give wrong numbers. **Try it on this branch**, below the list of changes, finds out more. One click does the following:

1. Saves the change on the branch. Your own unsaved edits go along, and the button names them.
1. Builds the datasets and transforms that changed, and everything that comes from them. A model that learns only on request isn't trained again, unless the change is in its own training.
1. Runs the flow tests, and compares the new rows with the ones of `prod`.

The result is a card in the chat:

| Part | Shows |
| --- | --- |
| The first lines | The steps that were built, the checks, and the flow tests, each with what failed. |
| **Against prod** | For each dataset that differs, how many rows were added, removed, and changed, and the columns that are new, gone, or of another type. Datasets that hold the same as in `prod` are listed below. |
| **Not checked** | What nobody has looked at: a dataset without a check, a transform without a flow test, a dataset without a key to compare rows by, one that `prod` doesn't have yet, or one that waits for an approval. |

**Nothing failed** means just that. Look at **Not checked** and at the rows that differ before you publish.

Every number on the card comes from the build, the flow tests, and the comparison, and none from the model. The model gets the result with your next question, so you can ask it why a number changed. To see what it was told, click **What the model was told about the last try**.

A click counts once. The next change needs another one, and there's no setting to skip it. The card stays until you close the browser tab. The run stays on the **Runs** page.

If somebody else saved the same flow meanwhile, nothing is saved or built. Click **Merge it into my edit**, look at the result, and try again.

You need the scopes `flow:write`, `flow:run`, `connection:use`, and `run:read` for it, and `dataset:read` on the branch and in `prod` for the comparison. The roles `analyst` and `developer` have them. Python code also needs `code:write`. Nothing can be tried on `main`.

!!! note

    A build on a branch reads and writes with the connections and parameters of the branch. If they aren't the ones of `prod`, the comparison shows that as well.

## Find out why a build failed

1. Open the page of the failed run.
1. Click **Explain** in the red message, or next to the error of a step.

The **Flow** page opens with the failed step selected, and the assistant says what the cause is.
If the cause is in the flow and you're on a branch, it also changes the flow. The change is an edit like every other: it's on the canvas, you can undo it, and nothing runs until you save and build.

![The Flow page after Explain: the assistant names the cause of the failed step on the right, and its change to summarize_activity is on the canvas, not saved yet](../images/assistant-explains.png)

You can't edit `main`. After it explained a run of `prod`, click **Fix it on a branch** and choose a branch, or create one. The chat goes on there.

To see what the assistant sent, click **What the model was told about the build**: the error, the checks that failed, the end of the log, and the definition of the step when it ran.

You can also ask about builds in your own words, such as "Which checks failed last night on `main`?" or "What would the next build run?". The assistant reads runs, logs, plans, and the results of checks. It can't start a build.

## Write missing descriptions

1. Switch to a branch, and open the flow.
1. Select nothing, and click **Describe** in the inspector. To describe one dataset and its columns, select it and click **Describe** on its **Schema** tab.
1. Read the proposed texts. Change what is wrong, and clear the checkbox of each text that you don't want.
1. Click **Accept**.

Only what you accept gets into the flow, as one change that you can undo. **Describe** never replaces a description that's already there.
A long list comes in parts of about 40 texts.

The texts come from names, types, code, and statistics. To get them in another language or shorter, say so in the chat. Descriptions don't change any data, so nothing is built again.

## Keep several chats

Every chat stays, with its name and its answers, until you delete it. Only you can read your chats.

- To start another one, click **New chat** above the chat.
- To go back to an older one, click **Chats** and choose it. A chat gets its first question as its name. You can rename and delete it in the list.

Chats belong to the project and not to a branch. The answer to a question always looks at the branch that is open.

## What the model sees

The assistant sends what a question needs to the address of the model:

- Your messages.
- Names, columns, types, descriptions, and the YAML of flows, with the values that you typed there.
- The problems that the check finds, and counts such as the number of missing values.
- The names of connections, and of the files and tables in them. Never their secrets.
- Of a try: the steps, checks, and flow tests that failed, how many rows and which columns differ from `prod`, and what wasn't checked.
- Of a build: its steps, errors, and plan, the results of checks, and the Python file of a step that failed. Never who started it.

Rows, and values such as the smallest and the largest one, are sent only if **It may see rows** is on for the model, and if you have `dataset:preview` yourself.

An error or a log can quote a row. If the model may not see rows, it gets no log, and an error only with the words that are in the flow or in every error. Everything else, and every number, is replaced by `…`:

```text
conversion from `str` to `i64` failed in column 'plan' for … out of … values: ["…", "…"]
```

A chat with a model that may see rows can hold some of them. You can't go on with it with a model that may not.

The assistant works with your permissions. It can't do or read anything that you couldn't, and what it asks the API for is in the [audit log](../manage/audit-log.md) under your name.

!!! warning

    A language model can be wrong, and text in your data can mislead it. Read the changes before you save them.

## Related pages

- See the [MCP server](../reference/mcp.md) to let an agent such as Claude Code work on a project.
- See [Configuration](../self-hosting/configuration.md#assistant) to limit where models may be.
