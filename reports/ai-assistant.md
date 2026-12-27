# An AI assistant that builds flows

Research and design of 2026-12-27. The phases 1 and 2 were built the same day. [What came out differently](#what-came-out-differently) says where the code left this plan.

## In short

- The assistant is a second tab of the pane on the right, beside the Inspector. You describe what you want, and it changes the flow on the canvas while you watch.
- Its changes are unsaved edits, like your own. You see them on the canvas, undo them, and save them yourself. It asks before a build and before a commit, and it can never publish.
- The model comes from you: an address, a key and the name of a model. Two types cover most of the market: anything that speaks the OpenAI API (OpenAI, Azure, OpenRouter, Ollama, vLLM and others), and Anthropic.
- The language model runs behind the server, so the key never reaches the browser. The tools run in the browser, because that is where the unsaved flow is.

## What others do

### Dataiku

Dataiku had a chat for flows, the Flow Assistant (14.4 to 14.6). Cobuild replaced it in 14.7, in June 2026.

| | Flow Assistant | Cobuild |
| --- | --- | --- |
| Opens from | A dataset's right panel | The right end of the project's top bar |
| Knows | The datasets you add to it | The open page, the selected objects, and what you name with `@` |
| Before it acts | Shows a plan, and you click Generate | Asks each time, or runs by itself. Deleting always asks. A plan mode came with 15.1 |
| Changes | Creates visual recipes | Creates and changes recipes, models, dashboards, notebooks and more. Runs recipes and reads their logs |
| Going back | A Revert button | None described in the pages I read. A view of the flow shows what Cobuild created |
| Model | | Dataiku's own service, or your own through a connection |

Also in Cobuild: private chats that you can rename and delete, instructions for the instance, the project and the person, and reusable skills.

Two things matter for this design:

- **The quality depends on the model.** Dataiku says that Cobuild needs models that can "reliably perform long reasoning and tool calling", and keeps a list of good, average and poor ones. A generic connection therefore needs a test that shows whether a model can do the job.
- **Its connections are managed by an admin** and shared, with the models allowed per group.

Sources: [Cobuild](https://doc.dataiku.com/dss/latest/ai-assistants/cobuild.html), [concept of Cobuild](https://knowledge.dataiku.com/latest/ui/cobuild/concept-cobuild.html), [setup and models](https://doc.dataiku.com/dss/14/ai-assistants/setup.html), [Flow Assistant](https://knowledge.dataiku.com/14/prepare-transform-data/visual-recipes/how-to-use-flow-assistant.html), [LLM connections](https://doc.dataiku.com/dss/latest/generative-ai/llm-connections.html), [release notes of 15](https://doc.dataiku.com/dss/latest/release_notes/15.html). The approval modes, the chat history and the plan mode come from machine summaries of long pages, not from the text itself.

### Mobbin

| Pattern | Seen in | For us |
| --- | --- | --- |
| Chat and canvas side by side, and the canvas stays usable | [Lindy](https://mobbin.com/screens/dd2a41b6-3782-45bb-a634-d38c6354ef24?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [AirOps](https://mobbin.com/screens/ff79a5c0-07ad-4a62-b1b4-189e90c55c88?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [n8n](https://mobbin.com/flows/dabde5fe-5158-4550-ab96-563ef45f39b4?tab=screens&utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes |
| Chat on the right | [n8n, an older version](https://mobbin.com/flows/8991c376-f30e-4158-849e-5e0cf671be18?tab=screens&utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [Rows](https://mobbin.com/screens/dd5651b0-9740-4616-9f31-e6f0e24c14d4?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes, as you asked. Most flow builders put it on the left, because their node settings are on the right |
| A chip that says what the chat is about | [StackAI](https://mobbin.com/screens/d28fbef0-7875-496e-b718-39b5ec04c37e?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) ("Entire Workflow"), [Jasper](https://mobbin.com/screens/b6797227-bd9e-4c8b-9089-2735abb5d2f0?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes, from the selection on the canvas |
| A switch between building and only asking | [Gumloop](https://mobbin.com/screens/ed78eb6a-f05b-4022-ac02-5de9dbc8f43c?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [Notion](https://mobbin.com/screens/0317bced-be59-439c-a6b9-9032b93835b4?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes. "Ask" is also what somebody on `main` gets |
| Each step as one quiet line that opens | [Retool](https://mobbin.com/screens/ff2d86cb-7892-4023-898b-bb2080c06e59?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) ("Edited code, 2 files") | Yes |
| A change as a card with Revert | [Base44](https://mobbin.com/screens/f73da0b8-ebd2-46f1-a673-783722cbf511?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes |
| Each step waits for "Add Step" | [AirOps](https://mobbin.com/screens/ff79a5c0-07ad-4a62-b1b4-189e90c55c88?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | No. With undo and an unsaved draft, that is one click too many per node |
| A question back, with answers to pick | [Gumloop](https://mobbin.com/screens/e36d2331-7848-4614-8620-a39ca4051ea9?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [Unify](https://mobbin.com/screens/eb0a7d62-597b-44ef-a6cc-4807476300ea?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes, second phase |
| First prompts to click | [Rows](https://mobbin.com/screens/dd5651b0-9740-4616-9f31-e6f0e24c14d4?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes, made from the flow that is open |
| A provider with name, key and an optional base URL | [Adaline](https://mobbin.com/screens/3bf39a0e-210e-474b-877b-8c03d93d3a98?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp), [Tines](https://mobbin.com/screens/2ff6c050-904f-4516-86e3-7efbfae44a45?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes |
| A failed test of the key, shown in the form | [n8n](https://mobbin.com/screens/2bc7754e-b104-4467-b354-74c9272b32ed?utm_source=claude&utm_medium=ai-assistant&utm_source_platform=mcp) | Yes |

## How it looks

- **Place.** The right pane gets two tabs, Inspector and Assistant. A third column would leave too little canvas: with both panes at 420 pixels, a 1440 pixel window has about 540 left. A button in the header and the key `I` open the assistant.
- **Selection.** While the Assistant tab is open, selecting a node does not switch to the Inspector. The node becomes a chip above the message field.
- **Answer.** Text, then one line per step, such as "Looked at events". An edit is a card with the nodes that were added, changed and deleted. A click on a name selects it on the canvas. The card says whether the check passed, and has **Undo**.
- **Canvas.** Nodes that the last answer touched carry a mark until the next message.
- **Asking.** A build shows its plan and the buttons **Build** and **Not now**.
- **Message field.** `@` names datasets and transforms. Below it: Build or Ask, the model, and Stop while an answer is written.
- **Empty states.** Without a model: what the assistant does, and **Connect a model** for those who may. On `main`: only Ask, with **Edit on a branch**. An empty flow offers "Describe what you want to build" beside its three buttons.

## Features

| | First | Second | Later |
| --- | --- | --- | --- |
| Build | Add, change, connect, rename and delete nodes. Check after each edit, and repair what fails | Build and follow the run. Commit | Flow tests, notebooks |
| Understand | Explain the flow or a node. Look at columns, and at rows if allowed | SQL questions, profiles, why a step failed | Models and evaluations |
| Control | Undo per answer, Build or Ask, Stop | Plan first for larger requests, questions with answers to pick | |
| Context | Selection, open flow, problems, `@` | The assistant in the node editor. "Fix with the assistant" on a problem or a failed run | Instructions per project, in the manifest |
| Chats | One at a time, kept on the server, new chat | List, rename, delete | |
| Models | OpenAI-compatible and Anthropic, with a test | Several, chosen in the message field | Azure sign-in, Bedrock, Google Cloud. Tokens and limits per person |

## How it works

```mermaid
sequenceDiagram
  participant B as Studio in the browser
  participant S as API
  participant M as Your model
  B->>S: Message, selection, problems
  S->>M: Instructions, chat, tools
  M-->>S: Text and tool calls
  S-->>B: The same, as a stream
  B->>B: Edit the unsaved flow (one undo step)
  B->>S: check or preview, with the unsaved text
  S-->>B: Problems, columns, rows
  B->>S: Results of the tools
  S->>M: Next step, until the model has no more calls
```

**Why the tools run in the browser.** The open flow exists only there, in `useFlowDocument`, with its undo history. The Studio already sends unsaved text to `check`, `preview` and `profile` as `overrides`. So a tool is a function that does what a click does: it calls the edits of `entities/flow` or an endpoint, with the session of the person. Scopes, the environment and the audit log then need no new rules.

What I decided against:

- **The whole loop on the server.** The API runs under WSGI with 2 processes and 16 threads each. An answer with ten steps would hold one of 32 threads for minutes. It would also need its own copy of the unsaved flow, and a way to merge it back. With tools in the browser, a request lasts for one step of the model.
- **The loop in Temporal.** It would survive a closed tab, but the unsaved flow would not, and there is no channel that streams text back.
- **The MCP server inside the API.** Its tools work on commits, not on the unsaved flow. They stay the model for names, descriptions and what an answer leaves out.

### Tools of the first phase

| Tool | Runs | Does |
| --- | --- | --- |
| `flow_get` | Browser | The graph, and the YAML of a flow as it is on the screen |
| `schema_get` | API | The fields of an op or a transform. The whole schema has about 153,000 characters, so the instructions hold only the overview of 6,800 |
| `nodes_set` | Browser | Adds or replaces whole nodes from YAML. The rest of the file stays as it is. Answers with the problems and the columns that follow |
| `nodes_delete`, `node_rename` | Browser | As on the canvas, with every place that uses the name |
| `dataset_get` | Browser | Columns and statistics |
| `connection_list`, `connection_browse` | Browser | Where data can be read from |
| `preview_create` | Browser | 20 rows, only if the model may see rows |

`nodes_set` is the important choice. Models write YAML of a node well. Whole files cost many tokens and can lose somebody's edit, and a tool per click takes many steps for one join.

The definitions of the tools live on the server, the functions in the Studio. A browser can't add tools or change the instructions. The Studio stops after 25 steps per message.

### Undo

The Studio remembers the text before an answer. **Undo** on the card puts it back as one edit, which `⌘Z` can take back again. If somebody edited the flow after the answer, the button says so and does nothing, because it would lose that edit.

### Libraries

| | Choice | Why |
| --- | --- | --- |
| Talks to models | [Pydantic AI](https://pydantic.dev/docs/ai/models/overview/) (`pydantic-ai-slim`, MIT) | One interface for OpenAI-compatible servers, Anthropic, Google, Bedrock and others. Tools that run elsewhere are a [feature of it](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/), and it speaks the [protocol of the AI SDK](https://pydantic.dev/docs/ai/integrations/ui/vercel-ai/), also from Django |
| Chat in the Studio | [AI SDK](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage) (`useChat`) | Streaming, tools in the browser, approvals and Stop. Only its hook, no service of Vercel |
| Text of answers | `react-markdown` | Smaller than `streamdown`, which was the first idea. Images are off, see below |

Not LiteLLM: it is the best known, but its packages on PyPI were [compromised twice in 2026](https://www.helpnetsecurity.com/2026/10/22/litellm-compromised-supply-chain-attack-pypi-docker/), in March and in October, with malware that steals keys. Whoever runs a LiteLLM proxy can still connect it, because it speaks the OpenAI API.

All of it goes into the `server` extra. The engine gets no new library, so projects need no new lockfile.

### On the server

A new Django app, `datenstrecke/assistant`:

- **`LanguageModel`**: project, name, type, settings, encrypted secrets, whether it may see rows, and the result of the last test.
- **`Conversation`**: project, branch, person, title and messages. Only its person can read it. The server keeps the messages from the start, because reasoning models expect their earlier thoughts back unchanged, and Pydantic AI does not trust those from a browser.
- **`providers/`**: one file per type, derived from `BaseProvider`, as with connections. The form in the Studio follows from the fields.
- **Endpoints:** list, set, delete and test a model. List, get and delete conversations. One endpoint that answers as a stream.

A model is not a type of connection, although it looks like one. The secrets of connections are handed to the Python code of a project, and the key of a model must not be.

## The connection to a model

| Field | OpenAI-compatible | Anthropic |
| --- | --- | --- |
| Name | Yes | Yes |
| Address | Required, such as `https://api.openai.com/v1` or `http://ollama:11434/v1` | Optional |
| Key | Optional, because local servers have none | Required |
| Model | Suggested from the server's list where it has one, or typed | The same |
| Headers | Optional, for gateways | Optional |
| May see rows | Off at first | Off at first |

**Test** asks the model to call a small tool, and says which of three things work: the server answers, the text streams, and the model calls tools with valid arguments. A model that fails the third can only be used for Ask without tools, so the form says that it does not suit the assistant.

I would keep the model per project, under **Settings**, for whoever has `connection:write`. That is how connections work already. Keys per person, or one model for the whole instance, can come later with the same table.

## Access, privacy and safety

- **New scope `assistant:use`** for analysts, developers, operators and admins, because an answer costs money and sends data out. It gives nothing else: every tool still needs its own scope.
- **What the model sees:** names, columns, YAML, problems and messages. Rows and values such as minimum and maximum only if the switch of the model is on and the person has `dataset:preview`. The first message says which address the data goes to.
- **Never a tool:** publishing, approvals, members, tokens, secrets, and deleting projects. The MCP server leaves out the same, except for publishing.
- **Text in data can try to give orders.** Rows, files and logs reach the model marked as data. What it could do with such an order is small, because edits stay unsaved, and builds and commits ask. Markdown loads no images, because an address of an image could carry data out.
- **Python code:** a preview of code that the model wrote runs on a worker. It takes `code:write`, and it asks each time.
- **The address of a model** is reached from the API, so somebody with `connection:write` could point it at an internal service. Local models need exactly that. The documentation should say it, and an installation can limit it with a list of allowed hosts.

**To fix first:** the `sql` transform takes any Polars statement, and Polars can read and write files on the worker. The query page refuses that (`engine/explorations/statement.py`), the transform does not. Today a person has to write such a statement. With the assistant, a model writes it, and the check after each edit would run it.

## Phases

1. **Try the risky part.** Django streams an answer of Pydantic AI to `useChat`, with one tool in the browser, against a local and a hosted model.
2. **First version.** The guard for `sql`, the app `assistant`, the settings page, the pane, the tools above, undo, and documentation. Tests use the test model of Pydantic AI, so CI needs no key.
3. **Second version.** Builds, commits, logs, queries, plans, the list of chats, and the entry points in problems, runs and the node editor.
4. **A small benchmark.** Twenty requests on the two example projects, scored by whether the check passes and the columns are right. It gives the list of models that work, as Dataiku has one.

## What came out differently

- **The gap in SQL was wider.** Checks, filters and computed columns could read files as well, through a `SELECT` inside of the expression. All SQL of users now runs through `engine/sql.py`.
- **The check crashed** when a transform read a dataset whose own definition was broken. A model makes that mistake often.
- **Python code asks before it is in the flow**, not before a preview. Every check runs the code of a flow, also the one that the canvas asks for by itself.
- **One conversation per person and project.** A new chat deletes the old one, because there is no list of chats yet.
- **The canvas says which nodes are new** with a dashed outline, and with blue cards when it is zoomed out.
- **Compression in Caddy** held the stream back. The header `no-transform` turns it off for answers.

## Not tried yet

The first three points below are answered: the bridge works, `no-transform` keeps the stream flowing, and each process of the API writes at most 6 answers at once. That number is an estimate. No real model has been tried, only stand-ins that speak the two APIs.


- Pydantic AI is asynchronous and the API is not. The bridge between them is step one.
- Caddy compresses answers (`encode zstd gzip`). Whether it holds back a stream must be seen.
- A step of a slow model can take a minute, and 32 threads serve everybody. The endpoint needs a limit on simultaneous answers, and the number has to be measured.
- How well small local models write flows is unknown.
