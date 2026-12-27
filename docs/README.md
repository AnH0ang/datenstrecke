# Documentation

The user documentation of datenstrecke, built with [Zensical](https://zensical.org). It is published below the [website](../apps/website/README.md), which is the start page of the site.

| Path | What it holds |
| --- | --- |
| `docs/**/*.md` | The pages. The path of a file is its address |
| `docs/images` | The pictures |
| `docs/assets` | The logo and the style sheet |
| `zensical.toml` | The navigation, the look and the address of the site |

## Preview

```bash
just docs
```

The preview opens at `http://localhost:8000/datenstrecke/overview/` and reloads when a file changes. Before you commit, build the site. The build fails on a link to a page, a heading or a picture that doesn't exist:

```bash
just docs-build
```

## Write a page

Create a Markdown file with a `title` and a `description` at the top, and add it to `nav` in `zensical.toml`.

- Link to the file of the other page, such as `../build/checks.md#check-types`. The build doesn't check a link that starts with a slash.
- Indent what belongs to a list item by four spaces, such as a code block under a step.
- Write a note as `!!! note` and a warning as `!!! warning`, with the text indented by four spaces below it.
- Put the name of a file after the language of a code block: `title="flows/model.yaml"`.
- Draw a diagram in a code block with the language `mermaid`.

[Authoring in Zensical](https://zensical.org/docs/authoring/markdown/) lists the rest.

## Publish

`.github/workflows/docs.yaml` builds the site for every pull request that changes it. On `main`, it then publishes the site to GitHub Pages, with the documentation at <https://anh0ang.github.io/datenstrecke/overview/>. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**. The site is public, even while the repository is private.

If the repository gets another name, or the site a domain of its own, change `site_url` in `zensical.toml`, and `base`, `ORIGIN` and `BASE` in `apps/website`.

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

The pictures of the website are taken in the same way, by `website.shot.ts`.

The code is in `apps/studio/screenshots/`:

- `<page>.shot.ts` takes the pictures of one page of the Studio. `shot("name", ready)` waits until `ready` shows and writes `images/name.png`.
- `setup.ts` signs in and prepares the projects. A picture that needs other data gets it here, because the pages run side by side and change nothing.

## Style

Pages follow the [Google developer documentation style guide](https://developers.google.com/style):

- Address the reader as "you", in the present tense and the active voice.
- Write titles and headings in sentence case. A heading for a task starts with a verb, such as "Create a branch".
- Put the condition before the instruction: "To build one dataset, select it and click **Build**".
- Use numbered steps for a procedure, with one action per step.
- Put names from the screen in bold, and code, file names and values in code font.
- Give every image alt text that says what the picture shows.
- Quote the Studio as it is written on the screen, even where its spelling differs from the page around it.
