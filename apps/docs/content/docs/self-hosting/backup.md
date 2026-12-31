---
title: "Back up and restore"
description: "Copy an installation to another place, encrypted, and bring it back on a new server."
---

A backup holds the databases, the git repositories, the snapshots, the uploaded files, and the models. [restic](https://restic.net) encrypts it, stores only what has changed, and keeps older states.
This page is for an installation with [Docker Compose](docker-compose.md).

## Set up the backup

1. Choose where backups go. A bucket at another provider than your server survives the loss of the server:

    ```bash title=".env"
    BACKUP_REPOSITORY=s3:https://s3.example.com/acme-backup
    BACKUP_KEY_ID=...
    BACKUP_KEY_SECRET=...
    BACKUP_PASSWORD=...
    ```

    Without `BACKUP_REPOSITORY`, backups go to the folder `backup` next to the Compose file, or to the one in `BACKUP_FOLDER`. For other places, see the [documentation of restic](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html).

1. Fill `BACKUP_PASSWORD` with a random value, such as the output of `openssl rand -hex 24`.
1. Make the first backup:

    ```bash
    docker compose run --rm backup
    ```

    It ends with `no errors were found`.

1. Run it regularly. This line of the crontab does it every hour:

    ```text title="crontab"
    17 * * * * cd /opt/datenstrecke && docker compose run --rm backup >> backup.log 2>&1
    ```

:::warning[Keep the .env file somewhere else]

The backup doesn't hold the `.env` file. Without `BACKUP_PASSWORD`, nobody can read the backup. Without `DJANGO_SECRET_KEY`, the secrets of connections stay encrypted in it. Keep a copy of the file in a password manager.

:::

You lose at most what happened since the last backup. The installation goes on running meanwhile: the databases are copied first, so every file that they name is in the backup too.

A backup keeps the last 24 hours, 14 days, 8 weeks, and 12 months. After that, what somebody has deleted is gone from the backups as well.

## Restore

A restore replaces everything in the installation with the state of a backup.

1. On a new server, put `docker-compose.yml` of the same release and your `.env` file into a folder. On the old one, stop the installation:

    ```bash
    docker compose down
    ```

1. Bring the newest backup back:

    ```bash
    docker compose run --rm restore
    ```

    For an older state, list the backups, and name one:

    ```bash
    docker compose run --rm --no-deps --entrypoint restic backup snapshots
    ```

    ```bash
    RESTORE_SNAPSHOT=ae0803ca docker compose run --rm restore
    ```

1. Start the installation:

    ```bash
    docker compose up -d --wait
    ```

1. Check that the databases and the files fit together:

    ```bash
    docker compose exec api python manage.py installation_verify
    ```

    It names every project with a repository or rows that are missing, and connections whose secrets belong to another `DJANGO_SECRET_KEY`.

The first build of each project takes longer, because its Python environment is installed again.

## Practise it

A backup counts once you have restored it. Do it on another machine before the first customer comes, and again every few months:

1. Follow the steps above on a machine that isn't your server, with `DATENSTRECKE_HOST=localhost`.
1. Write down how long it takes. That's the time that you can promise.
1. Run `installation_verify`, open a project, and build it.

A small installation with two projects was back after 17 seconds in our own exercise. With more data, copying it from the bucket takes most of the time.

## On Kubernetes

The chart has no backup of its own. Use the backups of your PostgreSQL service, and snapshots of the volumes `storage` and `mlflow`. Take the database first and the volumes afterwards, so that every file that the database names is there.

## Related pages

- See [Export a project](../concepts/projects.md#export-a-project) to take a single project along.
- See [Host several customers](several-customers.md) for the rest of what a hosted service needs.
