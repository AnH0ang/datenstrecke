# Documentation

The user documentation of datenstrecke, built with [Zensical](https://zensical.org).

| Path | What it holds |
| --- | --- |
| `docs/**/*.md` | The pages. The path of a file is its address |
| `docs/images` | The pictures |
| `docs/assets` | The logo and the style sheet |
| `docs/templates` | Parts of the page that differ from the theme |
| `CHANGELOG.md` | The changelog. The page `docs/reference/changelog.md` includes it |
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
- To explain a line of a long example, end it with `# (1)!` and write a numbered list right below the code block. The number becomes a marker that opens the text. Keep it for what the text of the page doesn't say.

A link shows a preview of its target when the reader points at it, so link to the heading that answers the question and not only to the page.

Don't add `[project.markdown_extensions]` to `zensical.toml`. One entry there replaces every extension that Zensical turns on by itself: notes, tabs, and diagrams then show up as plain text, and the build doesn't fail.

[Authoring in Zensical](https://zensical.org/docs/authoring/markdown/) lists the rest.

## Publish

`.github/workflows/docs.yaml` builds the site for every pull request that changes it. On `main`, it then publishes the site to GitHub Pages at <https://anh0ang.github.io/datenstrecke/>. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**.

If the repository gets another name, or the site a domain of its own, change `site_url`, `repo_url`, and `repo_name` in `zensical.toml`.

## Screenshots

The pictures in `images/` come from a script, not from a person. Take them again:

```bash
just screenshots
```

This starts the stack of the end-to-end tests, which `CONTRIBUTING.md` describes. The first run takes some minutes, because it also creates the sample projects `churn`, `bikeshare`, and `playground`. Later runs use them again. After a change to a sample or to an example, remove the stack first:

```bash
just e2e-down
```

To take the pictures of one page only, name its file:

```bash
just screenshots -k datasets
```

The code is in `e2e/screenshots/`:

- `test_<page>.py` takes the pictures of one page of the Studio. `shot(page, "name", ready)` waits until `ready` shows and writes `images/name.png`, unless it looks the same as the picture that is there.
- `pictures.py` has `shot` and what else the pictures share.

The projects come from `e2e/samples.py`, and the end-to-end tests use them too. A test names the project that it shows, such as `def test_triggers(page, bikeshare)`. A picture that needs other data gets it in `samples.py`, because the pages run side by side and change nothing.

What the projects don't have is played in the browser instead: the answers of a language model and of a web service, the leaderboard of a `train_auto` transform, and the weeks between two builds of a forecast.

## Style

Pages follow the [Google developer documentation style guide](https://developers.google.com/style):

- Address the reader as "you", in the present tense and the active voice.
- Write titles and headings in sentence case. A heading for a task starts with a verb, such as "Create a branch".
- Put the condition before the instruction: "To build one dataset, select it and click **Build**".
- Use numbered steps for a procedure, with one action per step.
- Put names from the screen in bold, and code, file names and values in code font.
- Give every image alt text that says what the picture shows.
- Quote the Studio as it is written on the screen, even where its spelling differs from the page around it.
