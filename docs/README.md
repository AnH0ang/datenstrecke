# Documentation

The website of datenstrecke: the start page, and the user documentation built with [Zensical](https://zensical.org).

| Path | What it holds |
| --- | --- |
| `docs/**/*.md` | The pages. The path of a file is its address |
| `docs/index.html`, `docs/home` | The start page, with its style sheet, script and fonts |
| `docs/images` | The pictures |
| `docs/assets` | The logo and the style sheet |
| `zensical.toml` | The navigation, the look and the address of the site |

## Preview

```bash
just docs
```

The preview opens at `http://localhost:8000/datenstrecke/` and reloads when a file changes. Before you commit, build the site. The build fails on a link to a page, a heading or a picture that doesn't exist:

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

## Change the start page

`docs/index.html` is plain HTML that Zensical copies as it is, so it has no template and no build step. It takes its colours from `frontend/src/app/styles.css` and its pictures from `docs/images/home-*.png`.

Say only what datenstrecke does today, and check it against the documentation:

- The code of `join_features` comes from `examples/churn/flows/features.yaml`, and its Polars code from `datenstrecke export join_features`.
- The plans in `docs/home/home.js` are what `datenstrecke plan` prints after each edit of the churn example. To record them again, build the example, make the edit, run the command, and undo the edit. Do it in the same folder, because the path of a file is a part of its fingerprint.

The build doesn't check the links of this page.

## Publish

`.github/workflows/docs.yaml` builds the site for every pull request that changes it. On `main`, it then publishes the site to GitHub Pages at <https://anh0ang.github.io/datenstrecke/>. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**. The site is public, even while the repository is private.

If the repository gets another name, or the site a domain of its own, change `site_url` in `zensical.toml`.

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
- `home.shot.ts` takes the pictures of the start page.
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
