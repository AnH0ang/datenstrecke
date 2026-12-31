# Website and documentation

The site <https://datenstrecke.com/>, built with [Fumadocs](https://www.fumadocs.dev) on [TanStack Start](https://tanstack.com/start). The start page shows the product, and the user documentation is below `/docs`.

| Path                                         | What it holds                                                                                               |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `content/docs/**/*.md`                       | The pages. The path of a file is its address below `/docs`                                                  |
| `content/docs/**/meta.json`                  | The order and the sections of the navigation                                                                |
| `content/docs/images`                        | The pictures                                                                                                |
| `content/legal/*.mdx`                        | The imprint and the privacy policy, at `/imprint` and `/privacy`                                            |
| `src`                                        | The site around the pages, in Feature-Sliced Design. The components and the colours come from `packages/ui` |
| `src/pages/home`                             | The start page. `model/stops.ts` and `model/features.ts` hold its texts and pictures                        |
| `scripts/check-links.ts`                     | The check for broken links, which is a part of the build                                                    |
| `CHANGELOG.md`, at the top of the repository | The changelog. The page `reference/changelog.md` includes it                                                |

## Preview

```bash
just docs
```

The preview opens at `http://localhost:5174/docs/` and reloads when a file changes. The search works in the built site as well as here. Before you commit, build the site. The build fails on a link to a page, a heading or a picture that doesn't exist:

```bash
just docs-build
```

## Write a page

Create a Markdown file with a `title` and a `description` at the top, and add its name to `pages` in the `meta.json` of its folder.

- Link to the file of the other page, such as `../build/checks.md#check-types`. The link also works on GitHub, and the site turns it into the address of the page.
- Indent what belongs to a list item by four spaces, such as a code block under a step.
- Number the headings of a procedure, such as `## 1. Start the stack`, to show them as steps. A link to the heading leaves the number out.
- Write a note between `:::note` and `:::`, and a warning between `:::warning` and `:::`, with an empty line after the first and before the second. A title goes in brackets: `:::tip[In a hurry?]`.
- Put the name of a file after the language of a code block: `title="flows/model.yaml"`.
- Code blocks that stand right below each other and have a `tab="Kubernetes"` become tabs.
- Draw a diagram in a code block with the language `mermaid`.
- To explain a line of a long example, end it with `# (1)` and write a numbered list right below the code block. Keep it for what the text of the page doesn't say.

A page that needs more than Markdown ends in `.mdx`: tabs with text in them (`<Tabs>`), cards (`<Cards>`), or keys (`<kbd>`). In such a file, `{` and `<` outside of code start an expression or a component, so keep to `.md` where it's enough.

[Markdown in Fumadocs](https://www.fumadocs.dev/docs/markdown) lists the rest.

## Pages of the HTTP API

The pages below `/docs/reference/api` have no files. The build draws them from `packages/api-client/openapi.yaml`, so they change with `just gen-api-client`. What a page says about an operation is the docstring of its class in Django. `src/shared/source/openapi.ts` has the names and the order of the groups, and leaves out what only the Studio calls. A new app of the server needs a name there.

## Parts of the site

Buttons, tabs, cards, notes, menus, and keys are the components of `packages/ui`. `src/shared/ui/markdown.tsx` says which one a page gets for its Markdown, and `src/shared/ui/layout.tsx` puts them into the header of Fumadocs. Code for the build only is in `src/shared/source`: the browser must not import it, and gets files such as `navigation.json` instead.

## Change the start page

The start page takes its pictures from `content/docs/images`, so `just screenshots` takes them again for both. What stands behind the name of a picture, such as `flow-canvas.png?w=2400&format=webp`, makes a smaller copy of it while the site is built. A `crop` says which part of a picture shows: where it begins and how wide it is, as shares of the whole. Import the `-dark.png` of the picture as well, because the page follows the light or dark mode of the reader.

Say only what is true, and link each claim to the page of the documentation that explains it. The lists of what fits and what doesn't are also in the `README.md` at the top of the repository, so change both.

## Imprint and privacy policy

Both cover this site and the demo, and nothing else. Whoever runs an installation needs texts of their own.

- **The name and the postal address** are not in the repository, because its history would keep them for good. The build reads them from `VITE_OPERATOR`, one line for each line of the address. The workflow takes them from the secret `OPERATOR`, and doesn't publish without it. To set it, run this, type the lines, and press Ctrl+D:

  ```bash
  cat | gh secret set OPERATOR
  ```

  Then run the workflow **Docs** again. A pull request from a fork doesn't get the secret, so its build says that the address is missing.

- **The email address** is `CONTACT` in `src/shared/config/site.ts`.
- **The privacy policy** has to say what is really done. Change it together with whatever changes that: another provider for the demo, a cookie, a font or a script from another server, or a new table that holds something about a person.

## Publish

`.github/workflows/docs.yaml` builds the site for every pull request that changes it. On `main`, it then publishes the site to GitHub Pages. For the first deployment, open **Settings** > **Pages** of the repository and set **Source** to **GitHub Actions**.

Every page becomes a file while the site is built, so there is no server. That includes the texts for AI tools (`llms.txt`, and a copy of each page that ends in `.md`), the index of the search, and the picture that a chat shows beside a link.

Until version 0.6, the pages had no `/docs` in their address. The site still has a small page at each of these addresses that leads on, because the Studio, the command line, and the page on PyPI of these versions link there.

The site has its own domain, `datenstrecke.com`. The domain is set in **Settings** > **Pages** of the repository, not by a `CNAME` file, which GitHub ignores for sites that a workflow publishes. Its DNS records are at Cloudflare: the apex has the four `A` and four `AAAA` records of GitHub Pages, and `www` is a `CNAME` for `anh0ang.github.io`. Leave the proxy of Cloudflare off for them, because GitHub renews the certificate itself. The old addresses below `https://anh0ang.github.io/datenstrecke/` lead to the domain.

For another domain, change `src/shared/config/site.ts` and `scripts/check-links.ts` too.

## Screenshots

The pictures in `content/docs/images` come from a script, not from a person. Each one exists in both modes: `inbox.png` is light, and `inbox-dark.png` shows the same moment in the dark mode. A page names only the light one, such as `![The inbox](../images/inbox.png)`, and the site shows the one that fits the mode of the reader. The build fails when one of the two is missing.

Take them again:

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

- `test_<page>.py` takes the pictures of one page of the Studio. `shot(page, "name", ready)` waits until `ready` shows and writes `name.png` and `name-dark.png`, unless they look the same as the pictures that are there.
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
