---
title: "Host several customers"
description: "What to switch on before companies that don't know each other share one installation, and what it can't do."
---

An installation can serve a single company or several that must not see each other. The defaults fit a single company.
This page is for you if you run datenstrecke for others, or if strangers can sign up.

## Checklist

| What | Setting | Without it |
| --- | --- | --- |
| [Run project code in a jail](#run-project-code-in-a-jail) | `DATENSTRECKE_SANDBOX=on` | Code can read the secrets of the server and the files of every project |
| [Close private networks](#close-private-networks) | `DATENSTRECKE_ALLOW_PRIVATE_NETWORKS=false` | Projects can reach other machines in your network |
| [An organization for each customer](#an-organization-for-each-customer) | `DATENSTRECKE_SIGN_UP_ORGANIZATIONS=true`, or create them yourself | Everybody comes into the same one |
| [Limits](#limits) | `DATENSTRECKE_LIMITS` | One customer can use up the server |
| [A domain for notebooks](#a-domain-for-notebooks) | `DATENSTRECKE_NOTEBOOK_HOST` | The code in a notebook can act as whoever opens it |
| [A captcha](#a-captcha) | `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | Programs can make accounts |
| [Backups](backup.md) | `BACKUP_REPOSITORY`, `BACKUP_PASSWORD` | A broken disk ends the service for everybody |

## Run project code in a jail

Whoever can write code in a project decides what runs on your workers. With the sandbox on, [nsjail](https://github.com/google/nsjail) starts that code, in builds, previews, checks, notebooks, and when packages are installed. Inside, it sees:

- The files of its own project, its Python environment, and the snapshots that others share with it
- No secret of the server, no other process, and no other project
- The internet, but not the services of the installation or the metadata of a cloud

MLflow stands behind a gateway that keeps each project in its own workspace.

`DATENSTRECKE_SANDBOX` has three values:

| Value | Meaning |
| --- | --- |
| `auto` | The default in Docker Compose. A worker uses the jail if the machine allows it. Otherwise, it writes an error to its log and goes on without. |
| `on` | A worker that can't make a jail doesn't start. Use this as soon as you don't know everybody. |
| `off` | Code runs beside the worker, as before version 0.8. |

To see which one applies, look for `sandbox checked` in the log of a worker:

```bash
docker compose logs worker | grep "sandbox checked"
```

On Ubuntu 23.10 and newer, the kernel can forbid programs without root to make a jail. Allow it on the host:

```bash
echo "kernel.apparmor_restrict_unprivileged_userns=0" | sudo tee /etc/sysctl.d/60-datenstrecke.conf
sudo sysctl --system
```

A step starts about 0.15 seconds later in a jail.

:::warning[A jail shares the kernel]

A flaw in the Linux kernel can lead out of any jail. Update the kernel of your server as soon as there is a fix. For code that you must expect an attack from, give a customer a server of their own.

:::

## Close private networks

Projects choose where they connect to: databases, webhooks, git hosts, and language models. This machine, the metadata of a cloud, and the services of the installation are closed to them in any case.

Other private addresses are open by default, because a company usually has its databases there. If you host customers, close them:

```bash title=".env"
DATENSTRECKE_ALLOW_PRIVATE_NETWORKS=false
```

To open a part again, name it:

```bash title=".env"
DATENSTRECKE_REACHABLE_NETWORKS=10.1.2.0/24,192.168.7.10
```

This counts for the code of projects and for the calls that the server makes for them. A name that leads to a closed address is refused, also after a redirect. If you have set `HTTPS_PROXY`, the calls of the server go through your proxy, and that one decides.

There's no IPv6 inside of the jail.

## An organization for each customer

Nobody in one [organization](../manage/organizations.md) learns anything about another one. There are two ways to them:

- **You create them.** On the **Organizations** page, click **New organization**, and add the first administrator. That person invites everybody else.
- **People create their own.** With an open sign-up and `DATENSTRECKE_SIGN_UP_ORGANIZATIONS=true`, everybody who signs up gets an organization of their own.

To move a project that is there already, call `POST /api/v1/projects/PROJECT/move` with the key of the organization. Its members keep their roles in it.

As an administrator of the instance, you see everything in every organization. Tell your customers.

## Limits

Set what counts for every organization, and other numbers for a single one with **Limits** on its page:

```bash title=".env"
DATENSTRECKE_LIMITS=projects=5,steps=2,notebooks=1,memory_gb=4,cpus=2,step_minutes=60,storage_gb=20,compute_hours=50,model_tokens=1000000
```

| Name | Limits |
| --- | --- |
| `projects` | How many projects there are |
| `steps` | How many steps of builds run at the same time. The others wait. |
| `notebooks` | How many notebook sessions run at the same time |
| `memory_gb` | The memory of one step, preview, or notebook. One that needs more is stopped. |
| `cpus` | The processors of one step, preview, or notebook. It takes the sandbox. |
| `step_minutes` | How long one step or preview may run |
| `storage_gb` | How much the snapshots take. When it's full, no build starts and no file is uploaded. |
| `compute_hours` | How long steps, previews, and notebooks run in a calendar month, added up |
| `model_tokens` | Tokens in a calendar month of the [models that you provide](configuration.md#provide-models-to-every-project). Models with a key of the project don't count. |

What you leave out has no limit. The numbers for `memory_gb` and `cpus` also have to fit your server: `steps` of every organization can run at once, up to `DATENSTRECKE_WORKER_THREADS` for each worker.

Whoever waits for a worker comes up in turns, one for each organization. So a hundred steps of one don't hold up the first step of another.

## A domain for notebooks

The code of a notebook runs in the browser of whoever opens it. At the address of the Studio, it could do what that person can. With a domain that holds nothing else, it can't. Each person gets a name of their own below it.

1. Register a domain only for this, such as `acme-notebooks.com`. A name below the domain of the Studio is weaker, because cookies can cross between the two.
1. Lead `*.acme-notebooks.com` to your server in the DNS.
1. Set the domain, and apply it with `docker compose up -d`:

    ```bash title=".env"
    DATENSTRECKE_NOTEBOOK_HOST=acme-notebooks.com
    ```

The proxy gets a certificate for a person when they open their first notebook. Let's Encrypt gives out a limited number of them for a domain each week.

## A captcha

[Turnstile](https://developers.cloudflare.com/turnstile/) of Cloudflare checks that a person signs up or asks for a new password. Create a widget in the dashboard of Cloudflare for the hostname of the Studio, and set both keys:

```bash title=".env"
TURNSTILE_SITE_KEY=0x4AAAAAAA...
TURNSTILE_SECRET_KEY=0x4AAAAAAA...
```

The browser of whoever opens these pages then loads a script from Cloudflare. Say so in your privacy policy. Google, GitHub, and GitLab check their people themselves, so their buttons have no captcha.

A captcha doesn't stop a person who wants free computing. Set tight [limits](#limits) for new organizations.

## What stays shared

- **The kernel** of the server, as [above](#run-project-code-in-a-jail).
- **A bucket for the snapshots.** Steps open it with the identity of the machine, and that identity opens the snapshots of every project. So with `DATENSTRECKE_SANDBOX=on`, a bucket can't be the store: keep the snapshots on a volume. With `auto`, a bucket goes on working, and projects can use that identity.
- **The disk.** `storage_gb` is checked before a build starts, and a step that runs can write more than that. Watch the free space of the server.
- **Groups and custom roles.** Groups come from the one identity provider of the installation, and everybody who is signed in can read the list of roles.
- **Pools.** A project can name every pool, unless you name the ones of its organization under **Limits**.

## Related pages

- See [Organizations](../manage/organizations.md) for what the people in one see.
- See [Back up and restore](backup.md) before the first customer comes.
- See [Configuration](configuration.md#code-of-projects) for all settings.
