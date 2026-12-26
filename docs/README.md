# Documentation

The user documentation of datenstrecke, built with [Mintlify](https://mintlify.com). `docs.json` holds the navigation and the look. Each page is an MDX file whose path is its address.

## Preview

You need Node.js 22.20 or later. `mise install` in the repository gives you a version that works.

```bash
just docs
```

The preview opens at `http://localhost:3000` and reloads when a file changes. Before you commit, format the pages and check the content, the build and the links:

```bash
just docs-format docs-check
```

## Publish

`.github/workflows/docs.yaml` runs the same checks for every pull request that changes the documentation. On `main`, it then publishes the site to GitHub Pages at <https://anh0ang.github.io/datenstrecke>. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**. The site is public, even while the repository is private.

The site is a static export of Mintlify. To build it on your machine in `_site`:

```bash
just docs-export
```

- `docs.json` has no `version`, because the search of an export finds nothing with version 2 of a theme. The recipe fails if that happens.
- The address of the site is in `docs.json`, under `seo`. Change it there if the repository gets another name or the site gets a domain of its own. A domain of its own also needs an export without a base path.

## Screenshots

The pictures in `images/` come from a script, not from a person. Take them again from a running stack:

```bash
just screenshots
```

The first run creates the projects `churn` and `playground` from the example and brings them into the state that the pictures show. Later runs use them again. To start over, delete both projects in the Studio.

To take the pictures of one page only, name its file:

```bash
just screenshots datasets
```

The code is in `frontend/screenshots/`:

- `<page>.shot.ts` takes the pictures of one page of the Studio. `shot("name", ready)` waits until `ready` shows and writes `images/name.png`.
- `setup.ts` signs in and prepares the projects. A picture that needs other data gets it here, because the pages run side by side and change nothing.

## Style

Pages follow the [Google developer documentation style guide](https://developers.google.com/style):

- Address the reader as "you", in the present tense and the active voice.
- Write titles and headings in sentence case. A heading for a task starts with a verb, such as "Create a branch".
- Put the condition before the instruction: "To build one node, select it and click **Build**".
- Use numbered steps for a procedure, with one action per step.
- Put names from the screen in bold, and code, file names and values in code font.
- Give every image alt text that says what the picture shows.
- Quote the Studio as it is written on the screen, even where its spelling differs from the page around it.
