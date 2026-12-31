# Security

## Which versions get fixes

Only the newest [release](https://github.com/AnH0ang/datenstrecke/releases). datenstrecke is before 1.0, and a fix comes with the next release, not as an update of an older one. [Update](https://anh0ang.github.io/datenstrecke/docs/self-hosting/docker-compose/#update) says how to get there.

## Report a hole

Please don't open a public issue for it. [Report it privately on GitHub](https://github.com/AnH0ang/datenstrecke/security/advisories/new), where only you and the maintainer can read it. You need a GitHub account.

What helps:

- The version, and how datenstrecke runs: with Docker Compose, on Kubernetes or only on the command line.
- What somebody can do with the hole, and what they need for it: no account, an account without a role, or a role or a [scope](https://anh0ang.github.io/datenstrecke/docs/reference/scopes/) in a project.
- The steps to see it, on an installation of your own and with made-up data.

Leave out real passwords, tokens and data. Holes in Temporal, MLflow, PostgreSQL, Caddy or marimo belong to those projects, unless datenstrecke uses them in an unsafe way.
