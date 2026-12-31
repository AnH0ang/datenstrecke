---
title: "Build with the assistant"
description: "Connect a language model of your choice, and let it explain a flow or a failed run, write descriptions, or change the flow for you on the canvas."
---

The assistant is a chat beside the canvas. You describe what a flow should do, and it adds, changes, and connects datasets and transforms while you watch.
It also says why a build failed, answers questions about the data, and drafts descriptions, checks, and flow tests.
It uses a language model that you connect yourself, from a provider or on a server of your own, or one that your installation provides.

![The Flow page with the assistant on the right: a question, the steps of the answer, and a list of the changes with an Undo button](../images/assistant.png)

## Before you begin

- To chat, you need the `assistant:use` scope. The roles `analyst`, `developer`, `operator`, and `admin` have it.
- To connect a model, you need `connection:write`, which `admin` has.

## Connect a model

An installation can [provide models](../self-hosting/configuration.md#provide-models-to-every-project) to every project. If the assistant already answers, you don't need to connect one.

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

A project can have several models. You choose one below the message field, also in the middle of a chat.

A model that the installation provides says so in the table. You can test it, but not change or delete it. If you connect a model with the same name, your project uses that one instead.

## Ask for a change

1. Switch to a branch, and open the flow.
1. In the pane on the right, click **Assistant**, or press <kbd>I</kbd> while the canvas has the focus. If the pane is closed, the **Assistant** button is at the top right of the canvas.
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

## Ask about the data

Ask a question such as "Which plan had the most customers last month?". The assistant answers with an SQL query over the datasets of the branch that is open. On `main`, that is `prod`. Like the [Query page](../operate/explore-data.md#query-all-datasets-with-sql), it can only read.

A card in the answer shows what it rests on:

| Part | Shows |
| --- | --- |
| The query | The SQL as it ran. To change it, click **Open on the Query page**. |
| The rows | The first rows of the result, and how many there are. |
| The datasets | Each dataset that the query read, and when its snapshot was built. |
| Warnings | A dataset that is older in `prod` than its [`max_age`](../reference/datasets.md#highest-age) allows, one with a check that fails or warns, or one that is deprecated. |

All of this comes from the API, and none of it from the model. The sentences around the card are the model's, so read the query before you use a number: it says which rows count.

The query runs only if the model [may see rows](#what-the-model-sees), and if you have `dataset:preview`. Otherwise the assistant writes the query, and you click **Run it**. The rows then stay in your browser, and the model never gets to know them.

## Write missing descriptions

1. Switch to a branch, and open the flow.
1. Select nothing, and click **Describe** in the inspector. To describe one dataset and its columns, select it and click **Describe** on its **Schema** tab.
1. Read the proposed texts. Change what is wrong, and clear the checkbox of each text that you don't want.
1. Click **Accept**.

Only what you accept gets into the flow, as one change that you can undo. **Describe** never replaces a description that's already there.
A long list comes in parts of about 40 texts.

The texts come from names, types, code, and statistics. To get them in another language or shorter, say so in the chat. Descriptions don't change any data, so nothing is built again.

## Draft checks for a dataset

The Studio [suggests checks](checks.md#start-from-suggested-checks) from the rows that a dataset has now. The assistant chooses the ones that matter among them and says what each is for:

1. Switch to a branch, open the flow, and select a dataset that was built.
1. On its **Checks** tab, click **Draft checks**.
1. Read each proposal: the reason, the check as it would stand in the flow, and what the rows say today. Clear the checkbox of each check that you don't want.
1. Click **Add**.

The assistant can't make up a check. It can only choose among the suggestions, and set another bound, tolerance, or severity. The card says when a bound is another one, because nobody has tried it on the rows yet: the next build does. A model that [may not see rows](#what-the-model-sees) only reads which columns a suggestion is about, and nothing of what was found in them.

What you take is an unsaved change that you can undo, like every other one.

## Draft flow tests for a transform

A [flow test](flow-tests.md) gives a transform a few made-up rows and compares the result with the rows that you expect. The assistant can write some:

1. Switch to a branch, open the flow, and select a transform that works on rows alone, such as a `query`.
1. On its **Form** tab, click **Draft flow tests**.
1. For each test, read the rows that go in and the ones that have to come out. The badge says whether the test **Passes** or **Fails** on the flow as it is on the canvas.
1. Click **Save**. The button names the branch.

Check the expected rows yourself. The assistant worked them out, and a test with a wrong expectation protects the mistake. A test that fails isn't chosen at first, but it can be the one that found a mistake in the transform.

The tests go to a file such as `tests/features.yaml`, and their rows to `tests/fixtures/`, as one commit on the branch. Nothing is saved before you click. The rows are made up. A model that may see rows could still copy some, so the card shows every single one, and what you see there is exactly what is saved. To take the tests out again, [revert the commit](../operate/publish.md) on the **Changes** page.

You need `flow:run` to run the drafts, and `flow:write` to save them.

## Give the project rules

The assistant can keep to the habits of your project: how datasets are named, which units you use, and what it has to ask about first. Write them into a file `AGENTS.md` in the root of the project:

1. Switch to a branch, and go to **Files**.
1. Click **New file**, enter `AGENTS.md`, and click **Create**. You need `code:write` for it.
1. Write the rules as short sentences, and click **Save**.

```markdown title="AGENTS.md"
# Rules for this project

- A dataset is named after what one row stands for, such as `orders` or `station_days`.
- Every table that people read has a `unique` check on its key and a description.
- Amounts are in euros without tax. Times are in UTC.
- Ask before you change `invoices`: accounting reads it every morning.
```

The file is a part of the repository, so it has a history, and a change of it shows on the **Changes** page like every other one.
The assistant reads the version on the branch that is open, and says so above the message field: **Follows the rules in AGENTS.md**. It takes up to 10,000 characters, and says when it left out the rest. It reads no other file for this, and none in a folder.

| Belongs into the file | Belongs elsewhere |
| --- | --- |
| Names, units, and time zones | What a dataset or a column holds: its [description](#write-missing-descriptions) |
| Which datasets to start from, and which to leave alone | Who answers for a dataset, and whether to trust it: its [labels](../operate/datasets.md#say-who-answers-for-a-dataset) |
| What a table needs before others read it | What people should know about the project: `README.md` |

Rules are text, and they allow nothing. Whatever stands in the file, the assistant works with your permissions, sees rows only if the model may, asks before Python code runs, and can't save, build, or publish. If you ask for something that a rule speaks against, your word counts.

Other agents get the same rules through the [MCP server](../reference/mcp.md#tools), and many coding tools read `AGENTS.md` in a clone of the repository.

## Describe a branch before you publish it

On the **Changes** page of a branch, the assistant can write the title and the description for you:

1. Under **Describe it**, click **Draft it**.
1. Read the text and correct it. The model doesn't know why you made the change, unless a commit message says so.
1. Leave a field to save the text, or publish the branch.

The model gets the difference in each file, the commit messages, the columns that go away or change, what needs an approval, and the result of your last [try on the branch](#try-a-change-on-the-branch). To see exactly what it was, click **What the model was told about the change**.

Files that can hold rows, such as the fixtures of a flow test, go along only by their name, unless the model [may see rows](#what-the-model-sees) and you may too. The same is true for lockfiles, and long differences are cut.

**Undo** brings back what stood in the fields before. You need `flow:write` and `assistant:use`.

## Keep several chats

Every chat stays, with its name and its answers, until you delete it. Only you can read your chats.

- To start another one, click **New chat** above the chat.
- To go back to an older one, click **Chats** and choose it. A chat gets its first question as its name. You can rename and delete it in the list.

Chats belong to the project and not to a branch. The answer to a question always looks at the branch that is open.

## See what an answer took

Below each answer stands how many tokens the model read and wrote for it, such as `12,480 tokens in, 310 out`. An answer that uses tools asks the model several times, and the number covers all of these steps. Below the newest answer, the sum of the chat stands next to it. Point at the number to see how many tokens came from the cache of the model.

The numbers are what the model reports. If it reports none, nothing is shown, and if it leaves out some steps, the number starts with **At least**. An answer that broke off isn't counted. For the price, look at the account of your provider.

## What the model sees

The assistant sends what a question needs to the address of the model:

- Your messages.
- The [rules of the project](#give-the-project-rules), if it has any.
- Names, columns, types, descriptions, and the YAML of flows, with the values that you typed there.
- The problems that the check finds, and counts such as the number of missing values.
- The names of connections, and of the files and tables in them. Never their secrets.
- Of a try: the steps, checks, and flow tests that failed, how many rows and which columns differ from `prod`, and what wasn't checked.
- Of a branch that you let it [describe](#describe-a-branch-before-you-publish-it): the difference in the files that people write, and the commit messages.
- Of a build: its steps, errors, and plan, the results of checks, and the Python file of a step that failed. Never who started it.

Rows, results of queries, and values such as the smallest and the largest one, are sent only if **It may see rows** is on for the model, and if you have `dataset:preview` yourself.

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
