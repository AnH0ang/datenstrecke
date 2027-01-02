# Contributing

## Getting started

You need [Docker](https://docs.docker.com/get-docker/) with Compose 5.3 or newer, and [mise](https://mise.jdx.dev), activated in your shell.

```bash
git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
mise install   # the tools, at the pinned versions
just install   # the dependencies, and .env with random secrets
just dev       # the whole stack, with live reload
```

`just dev` prints the address of the Studio. Sign in with `DATENSTRECKE_ADMIN_EMAIL` and `DATENSTRECKE_ADMIN_PASSWORD` from `.env`.

It also prints the address of a mailbox, [Mailpit](https://mailpit.axllent.org), where every mail of the stack ends, such as the link to sign up. Nothing leaves your computer. To send through a real provider, set `MAIL_PROVIDER` in `.env`.

The stack is behind [portless](https://portless.sh), so that several checkouts can run side by side. For one plain port, `http://localhost:8080`, start it with `PORTLESS=0 just dev`. To change the port, set `DATENSTRECKE_PORT` in `.env`.

## Repository

| Path                               | Holds                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `datenstrecke/*`                   | The apps, one for each topic, after the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide). An app holds its topic whole: its part of the engine, and what the server adds to it. See [The engine](#the-engine) and [Django apps](#django-apps)                                                                                                                                                                                                           |
| `datenstrecke/mcp`                 | The MCP server for AI agents, a client of the HTTP API. A tool is a function in `tools`, listed in `tools/__init__.py` by what it can change                                                                                                                                                                                                                                                                                                                                           |
| `datenstrecke/releases`            | The Django app that looks once a day for a newer release. Its workflow runs on the interactive pool                                                                                                                                                                                                                                                                                                                                                                                    |
| `datenstrecke/frontend`            | The Django app that serves the Studio: its page, and where the page finds the files that Vite serves or has built                                                                                                                                                                                                                                                                                                                                                                      |
| `config`                           | Settings of the server                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `apps/studio`                      | The Studio, in Feature-Sliced Design. What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `src/shared/form`. Django serves it through [django-vite](https://github.com/MrBin99/django-vite): the built files in a release, and in development the ones of the Vite server, which the proxy puts at `/static/studio/`                                                                                       |
| `apps/docs`                        | The website with the user documentation, built with [Fumadocs](https://www.fumadocs.dev) on TanStack Start. `apps/docs/README.md` says how to preview it, write a page, and take its screenshots                                                                                                                                                                                                                                                                                       |
| `apps/desktop`                     | The app for the Mac: a window around the Studio of a server that a person names, built with [Electron](https://www.electronjs.org). See [The desktop app](#the-desktop-app)                                                                                                                                                                                                                                                                                                            |
| `packages/api-client`              | The typed client of the HTTP API. `openapi.yaml` comes from Django, and `generated` from `openapi.yaml`. See [Apps and packages](#apps-and-packages)                                                                                                                                                                                                                                                                                                                                   |
| `packages/ui`                      | The components of shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev), the colours, and the base of Tailwind CSS                                                                                                                                                                                                                                                                                                                                                |
| `packages/config`                  | The settings of TypeScript, oxfmt, oxlint and Steiger that the apps and packages share                                                                                                                                                                                                                                                                                                                                                                                                 |
| `Dockerfile`, `docker-compose.yml` | The deployment, from the image of a release, which `Dockerfile` builds. People download `docker-compose.yml` alone, so it holds the Caddyfile of the proxy too and needs no other file. `docker-compose.local.yml` changes it for a laptop, and a release offers both in one file. `docker-compose.dev.yml` builds the image from the checkout, runs the Vite server next to it, adds live reload, and keeps the dependencies in volumes, where each container installs what is missing when it starts. `docker-compose.e2e.yml` is for the [end-to-end tests](#end-to-end-tests) |
| `helm`                             | The Helm chart, the same deployment on Kubernetes. It needs nothing outside its folder, so a change to the proxy, the databases or the version of a third-party image goes into `docker-compose.yml` and into the chart                                                                                                                                                                                                                                                                |
| `e2e`                              | The end-to-end tests of the Studio, in `studio`, and of the desktop app, in `desktop`, and the scripts that take the screenshots of the documentation, in `screenshots`. All are Python, with Playwright and pytest, and show the sample projects that `seed.py` creates through the API                                                                                                                                                                                                                                    |
| `examples/churn`                   | The golden project. Tests build it, and it is a template in the Studio                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `examples/bakery`                  | The template that forecasts. Its demo data ends yesterday, so its checks have to pass on every day of the year                                                                                                                                                                                                                                                                                                                                                                         |
| `examples/bikeshare`               | The template that uses every feature. A test fails when a type or a field of the engine is missing in it                                                                                                                                                                                                                                                                                                                                                                               |

Adding a transform type, an op, a check or a connection means adding one file to the matching folder, with one class in it. The class registers itself, and its form in the Studio, its JSON Schema and its completion in the editor follow from its fields:

| To add                                                 | Folder in `datenstrecke`        | Derive from                                                                                                                                                                                                                           | The class says                                                                                                       |
| ------------------------------------------------------ | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| A transform type                                       | `transforms`                    | `BaseLazyTransform` for one that is only a plan, `BaseSingleTransform` for an op that is a node as well, `BaseTrain` for one that fits a model, `BaseTrainUnlabeled` for one that does so without a target, otherwise `BaseTransform` | Its ports, how its outputs come about, what the static check can tell, and how it reads as code                      |
| An op                                                  | `ops`                           | `BaseOp` for one Polars method that has its name, `BaseColumnsOp` for one that changes several columns alike, `BaseComputedOp` for one that adds columns by SQL, otherwise `BaseBuiltOp`                                              | The arguments, the change, the SQL, or the Polars calls. Its exported code follows from them                         |
| A check                                                | `checks`                        | `BaseRowCheck` for a rule about every row, which gets a tolerance, otherwise `BaseCheck`                                                                                                                                              | What it aggregates, its bounds, and its verdict                                                                      |
| A warning about a model                                | `learning/warnings`             | `BaseWarning`                                                                                                                                                                                                                         | When it warns, and what to do about it. The Studio's title for it is in `widgets/evaluation-report/ui/Warnings.tsx`  |
| The trees of another library                           | `learning/trees`                | `BaseTreeReader`                                                                                                                                                                                                                      | Which estimators it reads, and their nodes                                                                           |
| A question about a version that needs the model itself | `registry/questions`            | `BaseQuestion`                                                                                                                                                                                                                        | Its answer. An endpoint in `datenstrecke/registry` asks it on the interactive pool                                   |
| An object store                                        | `connections/types`             | `BaseFileConnection`                                                                                                                                                                                                                  | Its address and its credentials                                                                                      |
| Files on a server that Polars has no way to            | `connections/types`             | `BaseFetchedConnection`                                                                                                                                                                                                               | Its file system, as fsspec wants it, and how a file gets there                                                       |
| A database with a driver of its own                    | `connections/types`             | `BaseRowsConnection` when SQLAlchemy speaks its SQL, otherwise `BaseDriverConnection`                                                                                                                                                 | How to connect, and the query that lists its tables. Its driver is an extra in `pyproject.toml`. It connects to what `way` answers, so that an SSH server can stand in front of it                      |
| A service that hands out tables by their names         | `connections/types`             | `BaseServiceConnection`, with a `JsonService` that asks, signs in and hides secrets                                                                                                                                                   | How it reads, writes and lists. A check and a preview use the last snapshot, because such a service counts its requests|
| Any other connection                                   | `connections/types`             | `BaseConnection`                                                                                                                                                                                                                      | How it reads, writes and lists                                                                                       |
| A way to the next page of a web service                | `connections/types/pages`       | `BaseParamPages` when a parameter chooses the page, otherwise `BasePages`                                                                                                                                                                                                                           | The parameters or the address of the next page. Its name in the Studio is in `widgets/node-form/ui/RequestField.tsx` |
| A command of the command line                          | `cli/management/commands`       | `BaseWorkspaceCommand` for one that reads the project in an environment, `BaseProjectCommand` for one that only needs the folder, otherwise `BaseCliCommand`                                                                          | Its arguments, and what it prints. Its page is `apps/docs/content/docs/reference/cli.md`                             |

A Python package can add the same four families from outside, through entry points. `apps/docs/content/docs/build/plugins.md` says how, and a test runs its example. The base classes are what plugins derive from, so a change to one of them can break a plugin.

A check also needs its title and its starting values in the Studio, in `apps/studio/src/widgets/node-form/model/checks.ts`, and its fields in `ui/CheckForm.tsx` beside it. Without them, it can only be edited as YAML.

A dataset of another project is no connection type: `connections/types/shared.py` reads it from what the server puts into the payload, and nobody can make such a connection. Who may read what is in `catalog/selectors/offers.py`, which snapshots are meant for whom in `meant.py` beside it, and who reads what in `sharing.py`.

What a connection opens and has to let go of, such as a tunnel, ends in its method `close`, which is called after each step and each task.

`secrets` of a connection type names the fields that are encrypted, and `tuning` the ones that do not decide who gets the secrets, such as a folder or a timeout. After a change of any other field, the server asks for the secrets again. A new field counts as one of those until it is in `tuning`.

A connection type also needs its name and its group in the Studio: `apps/studio/src/widgets/connection-form/model/connection-types.ts`.

A file format is an entry in the list of `connections/types/formats.py`. One that can do more than Polars offers has a class of its own, such as `csv_format.py`, and a field in the Studio's `widgets/node-form/model/file-options.ts`. What the Studio finds out about a dropped file is in `connections/types/looks`: it only proposes options, which stand in the flow file from then on, so a build never guesses. An algorithm that the form offers and that `train_auto` compares is an entry in the list of `learning/algorithms.py`, one for clusters in `learning/unlabeled/clusterers.py`, and one for forecasts in `learning/forecasting/forecasters.py`.

A kind of language model for the assistant is a class in `datenstrecke/assistant/providers` that derives from `BaseProvider`. Name it in `TYPES` of `assistant/apis/language_models.py` and in the Studio's `LanguageModelForm.tsx`. A tool of the assistant is a class in `datenstrecke/assistant/tools`, which is what the model knows about it, and a function in `apps/studio/src/widgets/assistant/model/tools.ts`, which does it in the browser. A test compares the two, also in what a tool may do: one that changes something says `changes`, and one whose answer holds rows says `shows_rows`. The server doesn't offer such a tool where it isn't allowed, and `toolRun` refuses it as well, so no text in a file or a cell gets further. What can quote a value of a row, such as an error or a log, goes through `model/masking.ts` when the model may not see rows.

The assistant saves and builds nothing. **Try it on this branch** does both for one click of a person, in `model/tries.ts`. Its card comes from `model/proof.ts`, which takes every number from the API. What nobody has checked is a gap there, and never left out.

What the model drafts goes through `review` of `model/desk.ts` and is shown before anything happens, exactly as it would be saved. Checks come from the suggestions of the engine (`model/checks.ts`), flow tests run first (`model/test-drafts.ts`), and the rows of a query card come from the API (`model/queries.ts`).

A kind of channel for notifications is a class in `datenstrecke/connections/channels` that derives from `BaseWebhookKind`, or from `BaseChannelKind` when it takes no JSON. Name it in `Channel.Kind`, in `KINDS` of `connections/channels/__init__.py`, in `config/settings/rest.py` and in the Studio's `channel-kinds.ts`. An event that a rule can name is in `runs/notify.py`, with its title in `runs/services/notifications.py` and in the Studio's `rules.ts`.

A git host that shows the check of a branch on its pull request is a class in `projects/hosts` that derives from `BaseHost`. Name it in `Project.RemoteKind`, in `HOSTS` of `projects/hosts/__init__.py` and in the Studio's `RemoteSection.tsx`. What happens to a branch that is not the same on both sides is decided by `act_choose` in `runs/services/remote_sync.py`, from three states: here, there, and when both last had the same.

A public provider for the sign-in, such as Google, is an app in `config/settings/oidc.py`, its keys in `docker-compose.yml` and its logo in the Studio's `ProviderIcon.tsx`. It must say whether an address is verified, because members are added by their address. To try one with `just dev`, start the stack with `PORTLESS=0`: Google takes `http://localhost:8080` for a redirect URI, but no name that ends in `.localhost`.

What the Studio asks about rows outside of a flow, such as a chart or a correlation, is a class in `explorations/types` that derives from `BaseExploration`. It also needs an endpoint in `explorations/apis`.

The lineage of a column is worked out in the browser, by `apps/studio/src/entities/flow/model/follow.ts`. It knows an op that names its new columns in `into`, or that the check of the flow knows the columns of. An op that makes columns in another way needs a case in `opFollow`.

An item of a report is a class in `reports/items`, which derives from `BaseDataItem` when it shows data. The Studio draws it in `pages/reports/report-detail/ui/ReportItemCard.tsx`. A report that goes out by email shows it as a figure, a table or a text, in `item_block` of `reports/email/letter.py`. A kind of chart is a case of `Drawing` in `explorations/types/drawing.py`, which charts and reports share, and is drawn by `ChartPlot.tsx` in `widgets/chart-builder`. In an email, it is the small table of `reports/email/charts.py`. Which settings go together stands in both, in `problems` and in `allows` of `model/spec.ts`.

The type of a field of an op decides its control in the Studio. The types in `ops/fields.py` and `ops/pick.py` tell a column from an expression, a condition or a port. An op also needs an entry in the menu: its title, its group and what a new one starts with, in `apps/studio/src/widgets/node-form/model/ops.ts`. A form of its own is only worth it for a builder, such as the one of `case`.

What Polars lacks is a function in `functions`. Ops use it, the exported code calls it, and steps can import it from `datenstrecke`. It may not need a new library, because the engine runs with the lockfile of each project.

A function that the Studio completes and explains in expressions is an entry in `apps/studio/src/widgets/node-form/model/functions.json`. A test of the engine runs its example and compares the result.

Then use the addition in `examples/bikeshare`, where people look up how something is written. `test_bikeshare.py` names what is missing.

A theme of the Studio is two hues and how strong they are, as a rule for `data-palette` in `packages/ui/src/styles/colors.css`. How light each surface is stays the same, which keeps the text readable. A font is a package of Fontsource and a rule in `apps/studio/src/app/fonts.css`. Both need their name in `shared/lib/appearance/store.ts` and in `pages/appearance/model/options.ts`. Write the size of a text in `rem`, so that it follows the text size, except on what is laid out in pixels, such as the canvas (`in-pixels` in `styles.css` of the Studio).

A part of the guide for newcomers is an entry in `apps/studio/src/features/guide/model/chapters.ts`. Each of its steps names a page and an element there, which has the name as `data-guide`. Keep a part to four steps at most, and write each step so that it also fits a project other than the demo.

[Usage data](apps/docs/content/docs/self-hosting/usage-data.md) goes to PostHog only where an operator has set a token, and only about people who have agreed. Every audited operation is an event by itself, from `BaseApi`, so a new endpoint needs nothing. For something that no request says, such as the end of a run, call `usage_record` from `integrations/posthog.py`. Its facts hold no name that a person has chosen. In the browser, `src/shared/usage` takes such names out of all that the library collects. When you add an attribute that a style depends on, add it to `LOOKS` in `clean.ts`, or recordings are drawn without it. Try a part of the Studio on some people with `useFlag`.

A template is a class in `projects/templates`, with its files in `examples`. Name it in `projects/templates/__init__.py`, in `config/settings/rest.py` and in the Studio's `NewProject.tsx`.

An op that is a node as well has its settings in a class of their own, without the ones that name ports. The op and the transform both derive from it, so they can't drift apart, and the Studio shows the form of the op for both.

A transform type also needs its ports, its icon and its starting values in the Studio: `apps/studio/src/entities/flow/model/ports.ts`, `ui/NodeIcon.tsx` and `transformTemplate` in `model/edits.ts`.

## Apps and packages

The TypeScript side is one [pnpm workspace](https://pnpm.io/workspaces) with one lockfile, and [Turborepo](https://turborepo.com) runs its tasks. An app in `apps` is built and shipped. A package in `packages` is what apps import.

- **An app imports packages, and never another app.** A package never imports an app.
- **A package says in `exports` what can be imported.** Everything else in it is private. It has no build of its own: it exports its TypeScript, and Vite compiles it with the app.
- **Inside an app, [Feature-Sliced Design](https://feature-sliced.design) says what may import what.** Steiger checks it. In the Studio, only `src/shared/api` imports the API client, and adds to it what belongs to a browser session: the address, the CSRF token and the texts of errors.
- **Move code to a package when a second app needs it**, and not before. The API client is one already, because all of it is generated.
- **A shared component** is `@datenstrecke/ui/components/button`. It belongs in the package when it knows nothing about flows, runs or the API. Add one of shadcn with `pnpm dlx shadcn@latest add <name> --cwd packages/ui`. A text that a component brings itself is an entry in `src/labels.ts`, in English, and the Studio gives its translations in `src/app/labels.ts`.
- **A test that mocks a module, or loads one again,** has a name such as `tries.isolated.test.ts`. All other tests of the Studio share the modules that their worker has loaded, because loading them again for each file took most of the time.
- **Add a dependency** in the folder that uses it: `pnpm --dir apps/studio add <name>`. When a second one needs it too, move its version to `catalog` in `pnpm-workspace.yaml` and write `catalog:` in both `package.json` files.

`turbo.json` lists the tasks and their order, and the scripts in the top `package.json` start them: `pnpm lint` runs the checks side by side. Turborepo keeps the result of a task and shows it again while the files of the package stay the same. A task that reads files elsewhere therefore needs them in its `inputs`, as `test` has the examples. The cache is in `.turbo`, and all worktrees of a clone share it. Nothing is sent to a remote cache.

## The desktop app

`apps/desktop` is a client and holds no part of the product itself. Somebody enters the address of a server, and the app opens the Studio that this server serves, so the two always fit together. It runs on Macs with Apple Silicon, and each [release](#release) has it as a disk image.

| Command                | What it does                                                                                       |
| ---------------------- | -------------------------------------------------------------------------------------------------- |
| `just desktop`         | Runs it from the checkout. Its list of servers is another one than that of the installed app       |
| `just desktop-package` | Builds `apps/desktop/dist/package` with an app and a disk image, as a release has them              |

- **`src/main`** is the process with access to the computer. `address.ts` reads what somebody types, `check.ts` asks the server who it is, `servers.ts` keeps the list, `studio-window.ts` holds everything that a page may and may not do, and `menu.ts` has the menus of the Mac and of the Dock.
- **The Studio is a web page there like in any browser.** It reaches neither Node.js nor files, and every link to another site opens in the browser. Keep it that way: whoever runs a server decides what its pages do.
- **Each server has a session of its own,** with its cookies and its storage. Cookies do not know ports, so two servers on one computer would otherwise sign each other out.
- **Providers such as Google refuse the window of an app,** so people sign in there with the browser of their computer. `browser-sign-in.ts` makes up a secret and opens the page `/desktop-sign-in` of the server with its hash. Whoever is signed in there gets a code for one minute, and a link like `datenstrecke://sign-in?code=…` brings it to the app. The app exchanges the code and the secret for a session of its own. Another program that claims such links gets a code that is worth nothing. The part of the server is `authentication/services/sign_in_codes.py`. macOS only knows the links of a packaged app in a folder such as `/Applications`, so `just desktop` signs in with a password.
- **What the Studio and the app tell each other** is in `src/shared/studio.ts` and in `apps/studio/src/shared/config/desktop.d.ts`. The Studio asks for the sign-in with the browser, for the list of servers, for a notification and for the number at the icon in the Dock. The app sends what somebody chooses in a menu. App and server can have different versions, so nothing there may change its meaning or go away.
- **The bar at the top of the window** belongs to the Studio: `TitleBar.tsx` in `widgets/app-shell`. It moves the window, except at its buttons and at what lies above it, for which `styles.css` has the rule. An older server does not say `title_bar` in its answer to `GET /session`, and then the window keeps the bar of the Mac.
- **The icon** is `resources/icon.png`, drawn from `icon.svg` beside it. Its tile ends 100 pixels before the edge, where macOS cuts it with a shape of its own, so it has no line around it. After a change, render the SVG at 1024 pixels with a transparent background, and look at the packaged app in the Dock.
- **The app has no certificate of Apple,** because that costs money each year. Whoever [installs it](https://datenstrecke.com/docs/desktop/) has to allow it once in the settings of the Mac, and it can't update itself. Its signature without a certificate still has to be valid: otherwise macOS calls the app damaged and offers no way to open it.
- **Without encryption, only this computer can be reached,** because the password and the session would cross the network readable for everybody.
- **The window to choose a server** is in `src/renderer` and speaks the [languages](#languages) of the Studio. The menus are in English, like the entries that Electron brings.

## The engine

The engine is what runs in the environment of a project: on a worker of the server, on a laptop and in CI. It compiles flows, plans builds, runs checks and writes snapshots. It has no folder of its own. Each of its modules is in the app of its topic:

| App                  | Its part of the engine                                                                                                                                                                        |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `core`               | What every app builds on: the errors and how their messages read, YAML documents, expressions, names and hashes. `family.py` is how ops, checks and the other families register their members |
| `functions`          | What the package adds to Polars                                                                                                                                                               |
| `steps`              | The Python functions of a project                                                                                                                                                             |
| `connections/types`  | The connection types, with the file formats and the pages of a web service                                                                                                                    |
| `drift`              | How far the rows of a column have moved away from a reference                                                                                                                                 |
| `ops`                | The ops of a query                                                                                                                                                                            |
| `checks`             | The checks of a dataset                                                                                                                                                                       |
| `learning`           | Fitting, measuring and explaining models, with forecasts and models without a target. `tracking.py` is the one place that meets MLflow                                                        |
| `transforms`         | The transform types                                                                                                                                                                           |
| `flows`              | The file format (`flow.py`, `dataset.py`), the graph of a project (`project.py`, `loading.py`, `wiring.py`), plugins, the static check, flow tests, previews and profiles                     |
| `snapshots`          | The snapshot store, the statistics of columns, the history of builds and the checks that a snapshot proposes                                                                                  |
| `runs`               | The workspace, fingerprints, the plan and its executor, the checks of a snapshot (`verify.py`), triggers, and the runtime with its payload, which is how the server asks the engine           |
| `explorations/types` | Questions about rows outside of a flow                                                                                                                                                        |
| `reports`            | Reports: their files, their items and their numbers                                                                                                                                           |
| `registry/questions` | Questions about a version of a model                                                                                                                                                          |
| `catalog`            | What a deprecated dataset means for its readers (`labels.py`)                                                                                                                                 |
| `projects`           | A project folder on a laptop (`local.py`), the templates and the rules of a review                                                                                                            |

- **It never imports the server, and not Django either.** A worker runs it with the lockfile of the project, and nothing of the server is in there. What an app holds beside its part of the engine belongs to the server: the modules that the guide names (`models`, `services`, `selectors`, `apis`, `urls`, `admin` and `filters`), `activities`, `workflows` and `tracing` for Temporal, and a few of its own, such as `projects/repositories`, `registry/documents`, `reports/email` and `connections/channels`.
- **The [import contracts](#import-contracts) hold the line.** They fail when a module of the engine reaches Django or another library of the server, and when one of the lower apps imports a higher one.
- **From `core` to `transforms`, an app knows only the ones above it in the table,** except that checks read the numbers that `snapshots` keeps. From `flows` on, the apps know each other, because a flow names something of every app and the runtime answers for all of them. Plugins are loaded when `flows` is imported, so an app that flows build on would break that by importing `flows`.
- **It may not need a new library,** because it runs with the lockfile of each project. A library that only some projects need is an extra in `pyproject.toml` and is imported inside the function that uses it.
- **Its tests** are in the app of what they test and run without the server. They take the fixture `folder`, a project folder with two small files, where the tests of the server take `shop`, a project on the server. `projects/tests/folders.py` has the short ways to write a flow and to build it.

## Languages

The Studio and the server speak English, German, Spanish and Vietnamese. English stands in the code, and every other language in catalogs beside it, which are PO files. These are the ones for German, and `es` and `vi` have the same:

| Catalog                                        | Holds                                                                                                                                  |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `apps/studio/src/app/locales/de.po`               | The Studio, through [Lingui](https://lingui.dev). `en.po` beside it is generated and stays as it is                                    |
| `apps/desktop/src/locales/de.po`                  | The window of the desktop app to choose a server, and its questions                                                                    |
| `datenstrecke/locale/de/LC_MESSAGES/django.po` | The errors of the API, the scopes and the preset roles, through the translations of Django                                             |
| `datenstrecke/locale/de/LC_MESSAGES/engine.po` | The descriptions of the fields in the engine, which are the hints in the forms. The engine itself knows no other language than English |

After a change to a text, run `just gen-messages` and fill in what is empty in the catalogs of the Studio and the server. Then run it once more, because the server reads compiled catalogs. It needs GNU gettext, such as from `brew install gettext`. For a text on the server that resembles an older one, it guesses and marks the entry as `fuzzy`: correct it and remove the mark. A new description in the engine goes into `engine.po` by hand. `just verify` and the tests fail as long as a text is missing in one of the languages.

- **In the Studio,** write `` t`Save` `` for a text, `<Trans>` for a sentence with elements in it, and `plural(…)` or `<Plural>` for a number of things. Both also work in constants outside of a component, because `main.tsx` loads the language before anything else. For the same reason, another language loads the page again.
- **Keep a sentence in one piece.** One that is put together from parts, such as `` `${count} rows ${verb}` ``, has no order that fits every language. If a word has two meanings, say which one: `t({ message: "Run", context: "verb" })`.
- **A word of the API,** such as the status of a run, goes through `word(…)` from `shared/i18n`. Numbers and dates go through `shared/lib/format.ts`.
- **A field of a transform or an op** is called in its form as in the flow file. Add a new name to `NAMES` in `widgets/node-form/model/words.ts`, or a better label to the `LABELS` of the form, else it stays in English.
- **On the server,** mark the text of an `ApplicationError` with `_("…")`, and give what stands in it as `values`: `ApplicationError(_("No branch {name}"), values={"name": name})`. The message itself stays in English, for logs and for what is stored, because other people read it too. Only the API translates it, for whoever asked.
- **An e-mail** is in English, because most of them go to somebody else, whose language nobody knows. Only the links to sign up and to choose a new password are in the language of the request. For such a mail, hand the language to the thread that sends it, and to `mail_send`.
- **In English everywhere** are commit messages, logs, notifications, what the engine says about a flow or a run, and what is written only for the language model of the assistant. In `widgets/assistant/model`, look at who reads a text before you mark it.

German says "Sie", Spanish "tú" and Vietnamese "bạn". Vietnamese has one form for every number, so its plurals need only `other`.

For another language, add it to `LANGUAGES` in `config/django/base.py` and in `apps/studio/src/shared/i18n/language.ts`, to `lingui.config.ts`, and to the recipe `gen-messages`. Add its texts of Monaco (`widgets/code-editor/model/texts.ts`) and of cronstrue (`pages/triggers/model/schedule.ts`), and look up whether the fonts have its letters (`fontFits` in `shared/lib/appearance`).

## Django apps

They follow the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide):

- **Endpoints** (`apis`) are one class per operation. Each writes its `InputSerializer`, `OutputSerializer` and `FilterSerializer` (query parameters) out in full, with `inline_serializer` for what is nested, and shares none. A serializer lists fields and computes nothing. The handler reads the input, calls one service or selector and answers.
- **Services** write. They hold every rule, so that a rule also counts for a worker and a command. Arguments are keyword-only, and the name is `<entity>_<action>`.
- **Selectors** read. What a list can be filtered by is a filter set in `filters.py`.
- **Validation:** a service calls `full_clean()` before `save()`, or `model_update` from `common/services.py`, which does both for the fields that changed. Rows that two workers can write at once go through `update_or_create`, because it locks them.
- **Errors:** services and selectors raise `ApplicationError` (400) or, through `get_object`, `NotFoundError` (404). They never raise an HTTP error, because workers call them too.
- **After the commit:** what leaves the database, such as the start of a workflow, runs in `transaction.on_commit`. If it fails, the row must say so.
- **Django admin:** what has rules or belongs in the audit log is read-only there (`BaseReadOnlyAdmin`).
- **URLs** have a name: `reverse("api:runs:run-cancel", …)`.
- **Tests** mirror the modules: `tests/services`, `tests/selectors` and `tests/apis`, plus `tests/flows` for what goes through several services. The factories of a model are in the `tests/factories.py` of its app. The fixture `inline` replaces Temporal and runs the engine in the process of the test. Only `runs/tests/flows/test_process.py` starts the engine as a worker does.
- **Small modules:** one that covers several entities becomes a package with one module per entity, such as `runs/services`, and every importer names the module. Only `projects/repositories` lists its functions in `__init__.py`: as `repositories.branch_create`, they stay apart from the services with the same names.
- **Explicit code:** a few repeated lines are better than a helper that takes `**values`, a base class that only collects what its members share, or a name that is put together from a text.

Where the project differs on purpose:

| The guide or its example        | Here                                                                 | Why                                                                                              |
| ------------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Errors as `message` and `extra` | `drf-standardized-errors`                                            | The typed client knows its format                                                                |
| Limit and offset                | Cursor pagination                                                    | The audit log and the runs grow while somebody pages through them                                |
| Celery                          | Temporal. An activity calls one service, as a task does in the guide | Runs last for hours and wait for people                                                          |
| `ATOMIC_REQUESTS`               | `@transaction.atomic` on the service                                 | A request can wait two minutes for a worker, and would hold its database connection all the time |
| `TestCase`                      | pytest                                                               | Fixtures                                                                                         |
| `mypy`                          | Pyrefly                                                              |                                                                                                  |

## The command line

The command line is the app `cli`, made of Django management commands, one per file. Only `datenstrecke` on the command line installs this app, with `cli/settings.py`. The server never does, because `check`, `migrate` and `test` have the names of Django's own commands.

- **A command** prints with `self.stdout.write`. It raises `CommandError` for what it refuses, which ends with one line and exit code 2, and it ends with `sys.exit(1)` when a step, a check or a test failed.
- **Django is there to run commands.** It is a dependency of the package for that reason, and the command line imports nothing else of the server.
- **`cli/main.py`** starts it. It offers the commands of this app and none of Django's, which are for a server.
- **Tests** run a command inside the test with `command_run` from `cli/tests/utils.py`. `cli/tests/test_main.py` starts the command line as a person does.

## Import contracts

[import-linter](https://import-linter.readthedocs.io) checks what may import what. The contracts are in `pyproject.toml`, and `just imports` checks them:

| Contract                                                                               | Why                                                                                                                                                                    |
| -------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| What runs without the server never imports it                                          | The engine runs with the lockfile of a project, and the command line and the MCP server run on a laptop. Only the command line may use Django, which runs its commands |
| The apps of the engine build on each other in one direction                            | A lower app stays usable alone, and plugins are loaded only once every family is there                                                                                 |
| In an app, endpoints stand on services, services on selectors, and selectors on models | Workers and commands call the same services and selectors, so neither may need an endpoint                                                                             |

A contract that gets in the way is changed there, with its reason. Tests are left out of the contracts, because a test may use anything.

## Develop

| Recipe                   | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `just sync`              | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull. `just sync-backend` and `just sync-frontend` do one half                                                                                                                                                                                                                                                                                                                   |
| `just upgrade`           | Updates both lockfiles and installs from them                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `just format`            | Formats both halves and sorts the imports of Python                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `just lint`              | Lints both halves without fixing anything. For TypeScript, that includes the types, the layers and the translations                                                                                                                                                                                                                                                                                                                                                          |
| `just verify`            | Everything that CI checks: formatting, lint, types and structure of both halves, the [import contracts](#import-contracts), and the Helm chart. `just verify-backend`, `just verify-frontend` and `just verify-chart` check one part, and `just imports` only the contracts                                                                                                                                                                                                  |
| `just test`              | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments. `just test-backend -m servers` tests the connections against MySQL, SQL Server, Oracle and an Iceberg catalog in Docker, whose images take about 11 GB. Every run of pytest writes what it covers to `htmlcov/index.html`. `just test` also fails when all backend tests together cover less than 90 % |
| `just e2e`               | The [end-to-end tests](#end-to-end-tests), against a stack of their own                                                                                                                                                                                                                                                                                                                                                                                                      |
| `just gen-api-client`    | Regenerates the OpenAPI schema and the typed client after an endpoint changed                                                                                                                                                                                                                                                                                                                                                                                                |
| `just gen-messages`      | Writes texts that are new in the code into the catalogs of the [languages](#languages), and compiles the ones of the server |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container                                                                                                                                                                                                                                                                                                                                                                                 |
| `just manage <command>`  | Runs a `manage.py` command in the container                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `just docs`              | Previews the documentation at `http://localhost:5174/docs/`. `just docs-build` builds it and finds broken links                                                                                                                                                                                                                                                                                                                                                 |
| `just screenshots`       | Takes the screenshots of the documentation again, from the stack of the end-to-end tests                                                                                                                                                                                                                                                                                                                                                                                     |
| `just down`              | Stops the stack. The volumes stay                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `just reset`             | Stops the stack and deletes its volumes, with every project in them. The next start downloads the dependencies again                                                                                                                                                                                                                                                                                                                                                         |

## End-to-end tests

`just e2e` starts a stack of its own and runs pytest with Playwright against it. `docker-compose.e2e.yml` makes that stack from the production one, with an image of the checkout, a port and volumes of its own, and nothing from `.env`. So it never meets the stack of `just dev`. It stays up for the next run.

The first run on a machine needs the browser, and so does the first one after an upgrade of Playwright:

```bash
uv run playwright install chromium
```

| Command                  | What it does                                                               |
| ------------------------ | -------------------------------------------------------------------------- |
| `just e2e -k editor`     | Runs the tests with `editor` in their name or file. Arguments go to pytest |
| `just e2e --headed -n 0` | Runs them one after the other in a browser that you can watch              |
| `just e2e-desktop`       | Runs the tests of the desktop app, which opens its windows on your screen  |
| `just e2e-down`          | Removes the stack with everything in it                                    |

To look around in the stack, open `http://localhost:8090` and sign in with `admin@example.com` and `only-for-e2e`.

- **Mails** end in a Mailpit of the stack, at `http://localhost:8091`. `mail_link` in `e2e/api.py` waits for one and gives the link in it.
- **Sample projects** are fixtures: `churn`, `bikeshare` and `playground`. The first test that asks for one creates it through the API, which takes a minute or two. After that it stays in the stack, so run `just e2e-down` after a change to an example or to `e2e/samples.py`.
- **Tests only read them**, and the screenshots show them too. A test that writes takes the fixture `branch`, a branch of `churn` that no other test uses, so tests run side by side.

## CI

A pull request and `main` run the same recipes as a developer. The workflows are in `.github/workflows`:

| Workflow            | When                                       | What it does                                                                            |
| ------------------- | ------------------------------------------ | --------------------------------------------------------------------------------------- |
| `ci.yaml`           | On a pull request, and from `release.yaml` | Runs `just verify` and `just test` as jobs side by side, and builds the Python package  |
| `pull-request.yaml` | On a pull request                          | Checks that the title is a [conventional commit](https://www.conventionalcommits.org)   |
| `docs.yaml`         | After a change to the documentation        | Builds the site, and publishes it from `main`                                           |
| `release.yaml`      | On each commit on `main`                   | Runs `ci.yaml`, pushes the image of the commit, and keeps the [release](#release) going |

`ci.yaml` starts each check as a job of its own, so that none waits for another. The backend tests run on four machines, and [pytest-split](https://github.com/jerry-git/pytest-split) gives each of them a quarter, by the times in `.test_durations`:

- **A test without a time,** such as a new one, runs as well. It counts as an average one.
- **When the four take very different times,** record them again with `just test-backend --store-durations --clean-durations` and commit the file.
- **The file is in git and not in a cache,** because all four machines have to read the same times. Otherwise a test could end up on none of them.
- **The job `coverage`** puts the numbers of the four together, because only all tests together cover enough.

Each commit on `main` that passes gets the image `ghcr.io/anh0ang/datenstrecke:sha-<commit>`, with the full ID of the commit. No image means that the commit failed, or that its run isn't done yet. So a server that follows `main` waits for the image of the newest commit, and then starts the Compose file of that commit with `DATENSTRECKE_IMAGE_TAG=sha-<commit>`. CI never calls a server.

Dependabot opens a pull request each week for new versions of the actions. For the lockfiles, run `just upgrade`.

## Release

[release-please](https://github.com/googleapis/release-please) makes the releases from the commits on `main`:

1. Merge pull requests as usual, with **Squash and merge** and a title that is a [conventional commit](https://www.conventionalcommits.org), such as `feat(server): Log what services do`. CI checks the title.
2. `.github/workflows/release.yaml` keeps a pull request open with the title `chore(main): release X.Y.Z`. It holds the changelog and the new version in `pyproject.toml`, `uv.lock`, `docker-compose.yml`, the `Chart.yaml` of the Helm chart and the `package.json` of the desktop app.
3. To run the checks on it, click **Approve workflows to run**. GitHub asks for that because a workflow opened the pull request.
4. Merge it. The workflow then tags `main` as `vX.Y.Z` and drafts the release with its changelog.
5. Once the commit has passed and has its image, the same run publishes both. The image gets the tags `vX.Y.Z` and `latest`. The Python package goes to [PyPI](https://pypi.org/project/datenstrecke/) as `X.Y.Z`. The release gets `docker-compose.yml`, `docker-compose.local.yml` and the app for the Mac for people to download, and becomes public. The image and the package are not built again, so a release is what CI has tested. Only the app is built here, by the job `desktop` on a Mac.

If a job fails, re-run the failed jobs of that run. The release stays a draft, which nobody else sees, until its image and its files are there. PyPI never takes the same version twice, so a mistake in a published package needs a new release.

| Title                                                       | Version before 1.0                                | Version from 1.0 on |
| ----------------------------------------------------------- | ------------------------------------------------- | ------------------- |
| `fix: …`, `perf: …`                                         | 0.1.0 → 0.1.1                                     | 1.1.0 → 1.1.1       |
| `feat: …`                                                   | 0.1.0 → 0.2.0                                     | 1.1.0 → 1.2.0       |
| `feat!: …`, or any other type with `!`                      | 0.1.0 → 0.2.0                                     | 1.1.0 → 2.0.0       |
| `docs`, `refactor`, `build`, `chore`, `ci`, `style`, `test` | No release of their own, and not in the changelog | The same            |

- **To choose the version**, such as 1.0.0, merge a commit with the line `Release-As: 1.0.0` at the end of its message.
- **To correct an entry of the changelog** before its release, edit the description of its merged pull request, and write the right message between the lines `BEGIN_COMMIT_OVERRIDE` and `END_COMMIT_OVERRIDE`. The next run takes it from there.
- Never change the version by hand. `.release-please-manifest.json` holds the last one, and `release-please-config.json` the rules.

The workflow needs two settings of the repository. Under **Settings** > **Actions** > **General**, turn on **Allow GitHub Actions to create and approve pull requests**. Under **Settings** > **General** > **Pull Requests**, set the default message for squash merging to **Pull request title and commit details**. Otherwise GitHub takes the message of the commit when there is only one, and nothing checks that.

GitHub creates the package of the image as private. To let everybody pull it without signing in, change its visibility to public in its settings, once. A public package can't become private again.

PyPI needs no token. It trusts the workflow, once the owner of the project on PyPI has added it as a [trusted publisher](https://docs.pypi.org/trusted-publishers/) with the owner `AnH0ang`, the repository `datenstrecke`, the workflow `release.yaml` and the environment `pypi`. Before the first release there is no project yet, so add it as a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for the name `datenstrecke`. If a release came first, add the publisher and re-run the failed job.

## Not built yet

- Partitions and backfills. A dataset of files can read only what has changed (`runs/rereading.py`), but the transforms after it work on all rows
- Online serving, a picture of the lineage across projects, and OpenLineage events
