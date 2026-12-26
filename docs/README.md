# Documentation

The user documentation of datenstrecke, built with [Mintlify](https://mintlify.com). `docs.json` holds the navigation and the look. Each page is an MDX file whose path is its address.

## Preview

You need Node.js 22.20 or later. `mise install` in the repository gives you a version that works.

```bash
just docs
```

The preview opens at `http://localhost:3000` and reloads when a file changes. Before you commit, check the links and the image paths:

```bash
cd docs && pnpm dlx mint@latest broken-links
```

## Screenshots

The pictures in `images/` come from a script, not from a person. Take them again from a running stack:

```bash
just screenshots
```

The first run creates the projects `churn` and `playground` from the example and brings them into the state that the pictures show. Later runs use them again. To start over, delete both projects in the Studio.

To take the pictures of one page only, name its file:

```bash
pnpm --dir frontend screenshots datasets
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
