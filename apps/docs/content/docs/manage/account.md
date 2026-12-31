---
title: "Your account"
description: "Sign up, change your password, choose a new one when you forgot it, and sign in with a second factor."
---

The **Account** page shows your name, your email address, and your groups. Below, you manage how you sign in, and your [tokens](tokens.md).

To open it, click your name in the lower-left corner, and then click **Account and tokens**.

If you sign in through an identity provider, Google, GitHub, or GitLab, you manage your password there, and the parts of this page about passwords don't apply to you.

## Sign up

1. On the sign-in page, click **Sign up**.
1. Enter your email address, and click **Go on**. Where the page has a button for Google, GitHub, or GitLab, you can also use that and skip the rest.
1. Open the link in the email. It works once, for one day.
1. Enter your name, choose a password, and click **Create account**.

If you have an account already, the email says so. If no email arrives, check the address, look in your spam folder, and click **Send it again**.

If the page says that you need an invitation, ask an administrator, or somebody who can [add members](members.md#invite-somebody-without-an-account) to a project.

## Change your password

1. On the **Account** page, click **Change password**.
1. Enter your current password and the new one.
1. Click **Change password**.

You stay signed in here, and every other session of yours ends. If the installation has a mail server, you also get an email that says that your password was changed. If it wasn't you, tell an administrator, and [choose a new password](#choose-a-new-password-if-you-forgot-yours).

:::warning

Your API tokens go on working with the old and with the new password. If somebody else may know your password, look through the list under **Personal tokens** on the same page and [revoke](tokens.md#revoke-a-token) every token that you don't need or don't know.

:::

## Choose a new password if you forgot yours

1. On the sign-in page, click **Forgot your password?**
1. Enter your email address, and click **Send the link**.
1. Open the link in the email, and choose a new password.
1. Optional: If somebody else may have used your account, select **Also revoke all of my API tokens**. They don't end with the password.

The link works once, for one hour. The new password ends every session of yours.

If you asked more than once, every link of the last hour works until you use one of them. A password that you change on the **Account** page doesn't end them either. So whoever knows your old password can't make your link useless.

The page says the same for every address, so that nobody can find out who has an account. If no email arrives, check the address, and look in your spam folder. You can ask for up to five links an hour.

If the page says that the installation sends no email, ask an administrator. See [New passwords without a mail server](../self-hosting/sign-in.md#new-passwords-without-a-mail-server).

## Sign in with a second factor

With a second factor, your password alone isn't enough to sign in. The sign-in also asks for a code that an authenticator app shows, on your phone or in your password manager.

### Set it up

1. On the **Account** page, under **Second factor**, click **Set up**.
1. Scan the picture with your app. If the app can't scan, enter the key below the picture.
1. Enter the code that the app shows, and your password.
1. Optional: If somebody else may have used your account, select **Also revoke all of my API tokens**. They work without a code.
1. Click **Turn on**.
1. Save the recovery codes in a place that you reach without your phone, such as a printout. They're shown once.

Every other session of yours ends, because it began without a code. When a second factor is turned on or off, you get an email, if the installation has a mail server.

### Sign in with a code

Enter your email address and your password as usual, and then the code of the app. Each code works once, for about a minute.

If you don't have your phone, enter a recovery code instead. Each of the ten works once. The **Account** page says how many are left. For new ones, turn the second factor off and set it up again.

After five wrong codes, no code of the app works for 15 minutes. Each time that this happens again, the pause is twice as long, up to a day, until a good code comes. A recovery code always works.

If somebody has entered so many wrong codes, the next sign-in tells you. They knew your password, so [change it](#change-your-password) if it wasn't you.

### If you lost your phone and the recovery codes

Do the same if the sign-in asks for a code and you never set up a second factor. Then somebody else did, who knew your password.

Ask an administrator of the instance to take the second factor away. Then sign in with your password, and set it up again. See [Second factors](../self-hosting/access.md#second-factors).

### What it covers

The second factor protects your account from somebody who knows your password or reads your mail:

- **Your password.** Signing in with it always takes a code or a recovery code.
- **A link for a new password.** It replaces your password, but not the second factor. You still need a code to sign in.
- **An account at Google, GitHub, or GitLab that's new here.** Whoever reads your mail can make one with your address. So it doesn't open your account, and the sign-in page asks you to sign in with your password and a code. To change to such a provider, turn the second factor off first.

It doesn't cover the following:

- **Tokens.** They work without a code. Give each one only the [scopes](tokens.md#scopes-for-common-tasks) that it needs.
- **The identity provider of your company.** datenstrecke asks for no code there. When you first sign in through it, your password and your second factor end. Turn on the second factor of the provider.
- **An account at Google, GitHub, or GitLab that has opened your account before.** Turn on the second factor there.

## Usage data

If your installation follows how people use it, the Studio asks you once whether you agree. Until then, and after a no, nothing is sent. To change your answer, use the switch under **Usage data** on the **Account** page. When you turn it off, the page loads again.

If there's no such switch, your installation collects no usage data. See [What is sent](../self-hosting/usage-data.md#what-is-sent).

## Delete your account

1. On the **Account** page, go to **Delete my account**.
1. Enter your email address, and click **Delete my account**.

Your name, your address, your roles, your tokens, and your chats with the assistant are deleted at once. What you have built stays, and says that a deleted account has made it. The audit log gets the same name in the place of your address.

Commits in the repositories of projects keep your name and address, because git can't change one without changing every commit after it. Backups hold your data until they're [too old](../self-hosting/backup.md#set-up-the-backup).

If you're the last administrator of an organization with projects or other people, give somebody else the role first.

An administrator of the server can do it for you, if you can't sign in:

```bash
docker compose exec api python manage.py account_delete you@example.com
```

## Related pages

- See [Tokens](tokens.md) to let a program act for you.
- See [Appearance](appearance.md) to change how the Studio looks.
