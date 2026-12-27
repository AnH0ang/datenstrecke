datenstrecke has two ways to sign in. For production, connect an identity provider that speaks OpenID Connect, so that accounts and groups come from where you already manage them. Password sign-in exists for development and for installations without an identity provider.

## Connect an identity provider

1. In your identity provider, register a web application for datenstrecke.
2. Set its redirect URI to the following address:

   ```text
   https://DATENSTRECKE_HOST/accounts/oidc/oidc/login/callback/
   ```

   Replace `DATENSTRECKE_HOST` with the hostname of your installation.
3. Make sure that the application releases the `email` claim and, if you want to use groups, the `groups` claim.
4. In the `.env` file of the installation, set the address of the provider, the client ID, and the client secret:

   .env

   ```bash
   OIDC_SERVER_URL=https://login.example.com
   OIDC_CLIENT_ID=datenstrecke
   OIDC_CLIENT_SECRET=...
   OIDC_NAME=Company login
   ```

   `OIDC_SERVER_URL` is the issuer address of the provider, under which its discovery document is found.
5. If your provider never sends the `email_verified` claim, such as Microsoft Entra ID, confirm that people can't choose their own email address there. Then vouch for its addresses:

   .env

   ```bash
   OIDC_EMAIL_VERIFIED=true
   ```
6. Turn password sign-in off:

   .env

   ```bash
   DATENSTRECKE_PASSWORD_SIGN_IN=false
   ```
7. Apply the change:

   ```bash
   docker compose up -d
   ```

The sign-in page then shows a button that reads **Continue with** followed by the value of `OIDC_NAME`.

## Accounts and groups

With an identity provider, there's nothing to create by hand:

- **Accounts.** A person gets an account when they sign in for the first time. Their email address identifies them.
- **Groups.** The groups of a person come from the `groups` claim and are updated at each sign-in. You can give a role to a group in a project or on the instance. See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/members/index.md#groups>).
- **Access.** A new account has no access. Somebody must give the person, or one of their groups, a role.

To give a role to somebody before their first sign-in, add them by their email address. Their first sign-in opens that account only if the provider verified the address. Otherwise, the sign-in page says that they weren't let in.

## The first administrator

The person whose email address equals `DATENSTRECKE_ADMIN_EMAIL` gets the `instance-admin` role when they sign in. This person can then give access to everybody else on the **Access** page. See [Instance access](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/access/index.md>).

With an identity provider, only the address is needed, and the provider must have verified it. With password sign-in, the first start also creates the account with the password from `DATENSTRECKE_ADMIN_PASSWORD`.

## Use password sign-in

To let people sign in with an email address and a password, set the following value:

.env

```bash
DATENSTRECKE_PASSWORD_SIGN_IN=true
```

Without an identity provider, the sign-in page then also links to a sign-up form, where anyone who reaches the Studio can create an account. A new account sees no project until somebody gives it a role. To add a person as a member, ask them to sign up first.

> [!WARNING]
>
> Password sign-in has no second factor and no password reset by email, and nobody checks the address that a person signs up with. Before you give a role to an account, ask the person whether it's theirs. Use an identity provider for an installation that other people can reach.

If neither way is configured, the sign-in page says so and nobody can sign in.

## Related pages

- See [Configuration](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/configuration/index.md#sign-in>) for the variables on this page.
- See [Instance access](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/access/index.md>) for what the first administrator does next.
