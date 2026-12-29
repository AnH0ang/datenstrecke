---
title: "Sign-in"
description: "Connect an OpenID Connect identity provider, let people sign in with Google, GitHub or GitLab, or use passwords."
---

datenstrecke has three ways to sign in, and you can combine them:

- **An identity provider of your own.** For a company, connect a provider that speaks OpenID Connect, so that accounts and groups come from where you already manage them.
- **Google, GitHub, or GitLab.** For a team without an identity provider, let people use an account that they already have.
- **Passwords.** Password sign-in exists for development and for installations without a provider.

## Connect an identity provider

1. In your identity provider, register a web application for datenstrecke.
1. Set its redirect URI to the following address:

    ```text
    https://DATENSTRECKE_HOST/accounts/oidc/oidc/login/callback/
    ```

    Replace `DATENSTRECKE_HOST` with the hostname of your installation.

1. Make sure that the application releases the `email` claim and, if you want to use groups, the `groups` claim.
1. In the `.env` file of the installation, set the address of the provider, the client ID, and the client secret:

    ```bash title=".env"
    OIDC_SERVER_URL=https://login.example.com
    OIDC_CLIENT_ID=datenstrecke
    OIDC_CLIENT_SECRET=...
    OIDC_NAME=Company login
    ```

    `OIDC_SERVER_URL` is the issuer address of the provider, under which its discovery document is found.

1. Find out what your provider says in the `email_verified` claim. If it never sends the claim, such as Microsoft Entra ID, or says `false` for everybody, such as Keycloak with accounts from a directory, confirm that people can't choose their own email address there. Then vouch for its addresses:

    ```bash title=".env"
    OIDC_EMAIL_VERIFIED=true
    ```

    Without this, a person whose address the provider calls unverified gets no account.

1. Turn password sign-in off:

    ```bash title=".env"
    DATENSTRECKE_PASSWORD_SIGN_IN=false
    ```

1. Apply the change:

    ```bash
    docker compose up -d
    ```

The sign-in page then shows a button that reads **Continue with** followed by the value of `OIDC_NAME`.

## Sign in with Google, GitHub, or GitLab

Each of these providers is off until you set its client ID. You can turn on as many as you like, also next to an identity provider of your own.

1. Register an application with the provider, and set its redirect URI. Replace `DATENSTRECKE_HOST` with the hostname of your installation:

    | Provider | Where to register | Redirect URI |
    | --- | --- | --- |
    | Google | [Google Cloud console](https://console.cloud.google.com/auth/clients), as a client of the type **Web application** | `https://DATENSTRECKE_HOST/accounts/oidc/google/login/callback/` |
    | GitHub | [Developer settings](https://github.com/settings/developers), as an OAuth app | `https://DATENSTRECKE_HOST/accounts/github/login/callback/` |
    | GitLab | [Applications](https://gitlab.com/-/user_settings/applications), with the scopes `openid`, `profile`, and `email` | `https://DATENSTRECKE_HOST/accounts/oidc/gitlab/login/callback/` |

1. In the `.env` file of the installation, set the client ID and the client secret of each provider that you want to use:

    ```bash title=".env"
    GOOGLE_CLIENT_ID=...
    GOOGLE_CLIENT_SECRET=...
    GITHUB_CLIENT_ID=...
    GITHUB_CLIENT_SECRET=...
    GITLAB_CLIENT_ID=...
    GITLAB_CLIENT_SECRET=...
    ```

1. Apply the change:

    ```bash
    docker compose up -d
    ```

The sign-in page then shows a button for each provider.

!!! note

    Anybody can have an account at these providers, so anybody who reaches the Studio can sign in. A new account sees no project until somebody gives it a role. To let in only the people of your Google Workspace organization, set the audience of the Google application to **Internal**.

These providers differ from an identity provider of your own in two ways:

- **Addresses.** They let a person in only if they verified the person's email address.
- **Groups.** Groups from these providers are ignored, because anybody can create one with any name there.

For Microsoft Entra ID, or a GitLab that you host yourself, [connect it as an identity provider](#connect-an-identity-provider).

## Accounts and groups

With any provider, there's nothing to create by hand:

- **Accounts.** A person gets an account when they sign in for the first time. Their email address identifies them, so somebody who uses the same verified address at two providers has one account.
- **Groups.** The groups of a person come from the `groups` claim of your identity provider and are updated each time that they sign in through it. You can give a role to a group in a project or on the instance. See [Members and roles](../manage/members.md#groups).
- **Access.** A new account has no access. Somebody must give the person, or one of their groups, a role.

To give a role to somebody before their first sign-in, add them by their email address.
Their first sign-in opens that account only if the provider verified the address. Otherwise, the sign-in page says that they weren't let in.

If a person had a password before, it stops working when they sign in through a provider for the first time. Their sessions and their tokens end too, because nobody checked who chose that password.

!!! warning

    An identity provider that doesn't send the `email_verified` claim can't tell whether an address belongs to the person who uses it. datenstrecke still makes an account for somebody new. If people can choose their own address there, somebody can take the one of a colleague who hasn't signed in yet. Turn the claim on, or let only administrators change addresses.

## The first administrator

The person whose email address equals `DATENSTRECKE_ADMIN_EMAIL` gets the `instance-admin` role when they sign in.
This person can then give access to everybody else on the **Access** page. See [Instance access](access.md).

With a provider, only the address is needed, and the provider must have verified it. Otherwise nobody gets an account with this address. With password sign-in, the first start also creates the account with the password from `DATENSTRECKE_ADMIN_PASSWORD`.

If somebody already has an account with this address and isn't an administrator, that start sets its password, revokes its tokens, and disconnects its accounts at providers. The [audit log](../manage/audit-log.md) of the instance lists what ended.

## Use password sign-in

To let people sign in with an email address and a password, set the following value:

```bash title=".env"
DATENSTRECKE_PASSWORD_SIGN_IN=true
```

Without a provider, the sign-in page then also links to a sign-up form, where anyone who reaches the Studio can create an account.
A new account sees no project until somebody gives it a role. To add a person as a member, ask them to sign up first.

!!! warning

    Password sign-in has no second factor and no password reset by email, and nobody checks the address that a person signs up with. Before you give a role to an account, ask the person whether it's theirs. Use a provider for an installation that other people can reach.

If no way is configured, the sign-in page says so and nobody can sign in.

## Check which provider accounts open an account

An account at a provider opens an account in datenstrecke once somebody has signed in with it. Up to version 0.4.0, somebody with access to a session could also connect a provider account of their own, which then opened that account even after its password had changed. Later versions refuse that, but they keep what was connected before. After the update, look through the list once:

```bash
docker compose exec api python manage.py shell -v 0 -c "
from allauth.socialaccount.models import SocialAccount
for a in SocialAccount.objects.select_related('user').order_by('user__email'):
    who = a.extra_data.get('userinfo', a.extra_data)
    print(a.user.email, a.provider, a.uid, who.get('email') or who.get('login'), a.date_joined.date(), who.get('email_verified'))"
```

Each line has the address of an account, the provider, the ID there, the address or the name there, the date, and whether the provider verified the address. The last value is `None` if the provider doesn't say. A person has one line for each provider that they use. Look for an address or a name that isn't theirs, and ask the person about a line that ends with `False`.

To remove one, replace the provider and the ID with those of the line. This also ends every session of the account and revokes its tokens:

```bash
docker compose exec api python manage.py shell -v 0 -c "
from allauth.socialaccount.models import SocialAccount
found = SocialAccount.objects.get(provider='github', uid='12345')
found.user.set_unusable_password(); found.user.save(); found.user.tokens.all().delete(); found.delete()"
```

Then look at what the account did in the [audit log](../manage/audit-log.md). Somebody who signs in with a password needs a new one, which `python manage.py changepassword` sets.

## Find out why a sign-in failed

If a provider answers with an error, such as for a wrong client secret, the person is back on the sign-in page. The reason is in the log of the API, in the lines that say `sign-in failed`:

```bash
docker compose logs api
```

## Related pages

- See [Configuration](configuration.md#sign-in) for the variables on this page.
- See [Instance access](access.md) for what the first administrator does next.
