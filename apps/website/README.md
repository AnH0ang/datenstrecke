# Website

The start page of <https://anh0ang.github.io/datenstrecke/>, with the documentation below it. It is a React app built with Vite and Tailwind CSS, like the Studio.

| Path             | What it holds                                                              |
| ---------------- | -------------------------------------------------------------------------- |
| `src/sections`   | The sections of the page, one file each, with their text                   |
| `src/components` | What the sections are made of                                              |
| `src/plans`      | The plans of the section about builds, as `datenstrecke plan` printed them |
| `src/images`     | The pictures of the Studio                                                 |
| `scripts`        | Puts the page into the HTML of a build, and checks its links               |

The colours, the buttons, tabs, tables and the like come from `packages/ui`, which the Studio uses too.

## Develop

```bash
just website
```

The page opens at `http://localhost:5174/datenstrecke/` and reloads when a file changes. Its links to the documentation work in the built site only. To build that as it is published, with a check of the links on the page, run:

```bash
just site
```

The build renders the page to HTML, so that search engines, link previews and readers without JavaScript get all of it. A component must therefore render the same on a server as in a browser: read `window` and the like in an event handler or an effect only.

## Say only what is true

- The YAML of `join_features` comes from `examples/churn/flows/features.yaml`, and its Polars code from `datenstrecke export join_features`.
- The plans are recorded. To record them again, create the churn example and build it. For each entry in `src/plans/index.ts`, make the edit that its `diff` shows, write the output of `datenstrecke plan` to the file of the step, and undo the edit. Stay in the same folder, because the path of a source is a part of its fingerprint. `train_churn_on_request.txt` is the plan with the targets `churn_model churn_scores evaluation churn_by_plan`.
- The pictures come from `apps/studio/screenshots/website.shot.ts`. Take them again from a running stack with `just screenshots website`.

## Publish

`.github/workflows/docs.yaml` builds the site for every pull request that changes it, and publishes it from `main`.
