# Documentation

The user documentation of datenstrecke, built with [Zensical](https://zensical.org).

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

## Publish

The site at <https://anh0ang.github.io/datenstrecke/> has one version per release. Readers choose it in the menu next to the name of the site, and stay on the same page if the version has it.

| Address | What it shows | When it changes |
| --- | --- | --- |
| `/v1.2.0/` | The documentation of the tag `v1.2.0` | Never |
| `/latest/` | The newest release. The site opens with it | With every release |
| `/dev/` | `main` | With every merge that changes the documentation |

Link to a page under `/latest/` from outside the documentation, such as from the README.

`.github/workflows/docs.yaml` builds the site for every pull request that changes it, and publishes `main` and the tags. It uses [Zensical's fork of mike](https://zensical.org/docs/compatibility/mkdocs/mike/), which keeps the built pages of all versions in the branch `gh-pages`. Never edit that branch by hand.

To publish the documentation of a tag again, start the workflow with it:

```bash
gh workflow run docs.yaml --field tag=v1.2.0
```

This works for releases after `v0.2.0`. The older ones don't have mike yet, and were added by hand.

GitHub Pages allows 1 GB per site, and a version takes about 20 MB. To remove an old one, delete it from the branch, and then publish the rest:

```bash
git fetch origin gh-pages
just mike delete --push v0.1.0
gh workflow run docs.yaml
```

For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**. The site is public, even while the repository is private.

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
