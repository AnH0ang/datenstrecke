# Documentation

The user documentation of datenstrecke, built with [Fumadocs](https://fumadocs.dev) on Next.js.

| Path                  | What it holds                                                                                               |
| --------------------- | ----------------------------------------------------------------------------------------------------------- |
| `content`             | The pages, as MDX. The path of a file is its address, without folders in parentheses                        |
| `content/*/meta.json` | One tab of the site each, with its pages in order. A page that is missing there has no entry in the sidebar |
| `images`              | The pictures. A page names one as `/images/name.png`                                                        |
| `lib/site.ts`         | The address of the site                                                                                     |
| `app`, `components`   | The site around the pages                                                                                   |

## Preview

`mise install` in the repository gives you the right versions of Node.js and pnpm.

```bash
just docs
```

The preview opens at `http://localhost:3000` and reloads when a file changes. Before you commit, format the pages and run the check. It also finds links to pages and headings that don't exist:

```bash
just docs-format docs-check
```

## Write a page

Pages are Markdown with a few components, which need no import:

- `<Callout>` for a note, and `<Callout type="warn">` for a warning.
- `<Cards>` with a `<Card title="..." href="...">` for each link.
- A code block with the language `mermaid` for a diagram.
- `title="path/to/file.yaml"` after the language of a code block for the name of the file.

[Markdown in Fumadocs](https://fumadocs.dev/docs/next/markdown) lists the rest.

## Publish

`.github/workflows/docs.yaml` checks and builds the site for every pull request that changes it. On `main`, it then publishes the site to GitHub Pages at <https://anh0ang.github.io/datenstrecke>. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**. The site is public, even while the repository is private.

`just docs-build` builds the same files in `docs/out`. If the repository gets another name, or the site a domain of its own, change the address in `lib/site.ts`.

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
