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

:::note

Anybody can have an account at these providers, so anybody who reaches the Studio can sign in, unless you [close the sign-up](#decide-who-can-make-an-account). A new account can [create projects](#decide-who-can-create-projects), whose code runs on your workers. To let in only the people of your Google Workspace organization, set the audience of the Google application to **Internal**.

:::

These providers differ from an identity provider of your own in two ways:

- **Addresses.** They let a person in only if they verified the person's email address.
- **Groups.** Groups from these providers are ignored, because anybody can create one with any name there.

For Microsoft Entra ID, or a GitLab that you host yourself, [connect it as an identity provider](#connect-an-identity-provider).

## Accounts and groups

With any provider, there's nothing to create by hand:

- **Accounts.** A person gets an account when they sign in for the first time. Their email address identifies them, so somebody who uses the same verified address at two providers has one account.
- **Groups.** The groups of a person come from the `groups` claim of your identity provider and are updated each time that they sign in through it. You can give a role to a group in a project or on the instance. See [Members and roles](../manage/members.md#groups).
- **Access.** A new account sees no project of others. Somebody must give the person, or one of their groups, a role. Where the sign-up is open, it can [create projects of its own](#decide-who-can-create-projects).

To give a role to somebody before their first sign-in, add them by their email address.
Their first sign-in opens that account only if the provider verified the address. Otherwise, the sign-in page says that they weren't let in.

If a person had a password before, it stops working when they sign in through a provider for the first time. Their sessions, their tokens, and their second factor end too, because nobody checked who chose that password.

:::warning

An identity provider that doesn't send the `email_verified` claim can't tell whether an address belongs to the person who uses it. datenstrecke still makes an account for somebody new. If people can choose their own address there, somebody can take the one of a colleague who hasn't signed in yet. Turn the claim on, or let only administrators change addresses.

:::

## Decide who can make an account

`DATENSTRECKE_SIGN_UP` decides about people whom nobody has added. An installation from [Deploy with Docker Compose](docker-compose.md) or [Deploy on Kubernetes](kubernetes.md) sets it to `false`. Without it, sign-up is open.

| Somebody whom nobody added | Open | Closed |
| --- | --- | --- |
| Signs up with an email address and a password | Gets an account, once they opened the link in an email | The page asks for an invitation, and the API refuses |
| Signs in with Google, GitHub, or GitLab | Gets an account | Isn't let in |
| Signs in through your identity provider | Gets an account | Gets an account, because the provider decides who belongs to your company |

People who were added as a member come in either way, and so does the first administrator.

The sign-in page always links to the sign-up page, which shows the ways that are open: the providers, the form for an email address, or a note that it takes an invitation. The form needs all of the following:

- Password sign-in is on, and the sign-up is open.
- The installation can [send email](configuration.md#email).
- No identity provider of your own is connected. It decides who belongs to your company, so its button stands on the page instead.

:::note

Closing the sign-up doesn't decide who may add people. Whoever holds the `member:write` scope in a project, such as its `admin`, can [invite](../manage/members.md#invite-somebody-without-an-account) any email address. If passwords are on, the person makes an account with a password, also next to an identity provider of your company. To let in only the people whom your provider knows, turn passwords off with `DATENSTRECKE_PASSWORD_SIGN_IN=false`.

:::

Existing accounts stay as they are. To close the sign-up of a running installation, set the value and run `docker compose up -d`:

```bash title=".env"
DATENSTRECKE_SIGN_UP=false
```

## Decide who can create projects

Where the sign-up is open, whoever makes an account gets the role `organization-member` in the first [organization](../manage/organizations.md), or an organization of their own with `DATENSTRECKE_SIGN_UP_ORGANIZATIONS=true`. They can look around in a [demo project](../examples.md#look-around-in-the-demo-project) or start one of their own, and see no project of anybody else.

:::warning

Whoever creates a project is its administrator and can write Python code, which runs on your workers. Before you open the sign-up to strangers, follow [Host several customers](several-customers.md).

:::

To let people sign up without that, turn it off. A new account then sees an empty page until somebody gives it a role:

```bash title=".env"
DATENSTRECKE_SIGN_UP_PROJECTS=false
```

These people don't get the role by themselves:

- Those who made their account with version 0.5 or older
- Those who were added or invited, because whoever did that chose their role
- Those who come through your identity provider while the sign-up is closed

To give it to them, add the role `organization-member` to the person, or to a group of your identity provider, on the page of the [organization](../manage/organizations.md#give-somebody-a-role-in-the-organization). To take it away from somebody, remove it there.

## The first administrator

The person whose email address equals `DATENSTRECKE_ADMIN_EMAIL` gets the `instance-admin` role when they sign in.
This person can then give access to everybody else on the **Access** page. See [Instance access](access.md).

With a provider, only the address is needed, and the provider must have verified it. Otherwise nobody gets an account with this address. With password sign-in, the first start also creates the account with the password from `DATENSTRECKE_ADMIN_PASSWORD`.

If somebody already has an account with this address and isn't an administrator, that start sets its password, revokes its tokens, and disconnects its accounts at providers. The [audit log](../manage/audit-log.md) of the instance lists what ended.

Each start sets that password again, until the administrator [chooses another one](../manage/account.md#change-your-password) in the Studio. From then on, the value has no effect.

## Use password sign-in

To let people sign in with an email address and a password, set the following value:

```bash title=".env"
DATENSTRECKE_PASSWORD_SIGN_IN=true
```

People come in when a member adds them. They get a link with which they choose a password, by email or from that member. See [Invite somebody without an account](../manage/members.md#invite-somebody-without-an-account).

Where the [sign-up is open](#decide-who-can-make-an-account), anyone who reaches the Studio can also create an account, and with it [projects of their own](#decide-who-can-create-projects):

1. The person enters their email address on the sign-up page.
1. They get a link by email, which works once, for one day.
1. Behind the link, they enter their name and choose a password. That makes the account and signs them in.

So nobody gets an account with the address of somebody else. The page says the same for every address. If there's an account already, only its owner hears about it, in the email. If somebody gave a role to the address before, the new account has it.

:::warning

Up to version 0.6, nobody checked the address that a person signed up with. Before you give a role to such an older account, ask the person whether it's theirs.

:::

People [change their password](../manage/account.md) on the **Account** page. If they forgot it, they get a link for a new one by email.

Both links need a way to [send email](configuration.md#email). Without one, the pages say so, and an administrator helps: with an [invitation](../manage/members.md#pass-on-a-link-without-a-mail-server) or a [new password](#new-passwords-without-a-mail-server).

They can also set up a [second factor](../manage/account.md#sign-in-with-a-second-factor), whose codes the sign-in then asks for. It's for passwords only: people who come through a provider have the second factor of that provider. A person with a second factor can't change to Google, GitHub, or GitLab before they turn it off. See [What it covers](../manage/account.md#what-it-covers).

If no way is configured, the sign-in page says so and nobody can sign in.

### New passwords without a mail server

Set the password of a person on the server, and tell them:

```bash
docker compose exec api python manage.py changepassword pat@example.com
```

This ends every session of that person, but their [API tokens](../manage/tokens.md) go on working. They can then choose another password and revoke tokens on the **Account** page.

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

If a provider answers with an error, such as for a wrong client secret, or if datenstrecke doesn't let somebody in, the person is back on the sign-in page. The reason is in the log of the API, in the lines that say `sign-in failed`:

```bash
docker compose logs api
```

| Reason | What to do |
| --- | --- |
| `the address is not verified` | The person confirms their address at the provider. If your identity provider says this for everybody, see [Connect an identity provider](#connect-an-identity-provider). |
| `sign-up is closed` | Add the person as a member, or [open the sign-up](#decide-who-can-make-an-account). |
| `the account has a second factor` | The person signs in with their password and a code, or an administrator [takes the second factor away](access.md#second-factors). |
| `the address has a letter that looks like another one` | The person uses an address with plain letters at the provider. An address such as `boſs@example.com` can belong to somebody else than `boss@example.com`. |

## Related pages

- See [Configuration](configuration.md#sign-in) for the variables on this page.
- See [Instance access](access.md) for what the first administrator does next.
