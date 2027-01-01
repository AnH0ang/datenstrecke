---
title: "The app for the Mac"
description: "Install the desktop app, allow it in the settings of your Mac, and connect it to a server."
icon: Laptop
---

The app for the Mac shows the Studio in a window of its own, with an icon in the Dock, menus, and notifications.
It is a client: your projects stay on the server that you connect it to, and everything in this documentation works the same in the app and in a browser.

## Before you begin

You need:

- A Mac with Apple Silicon and macOS 13 or newer.
- The address of a server, which is where you open datenstrecke in your browser. If you have none, [start one on your own computer](quickstart.md#start-the-stack).

## Install the app

1. Download [datenstrecke-mac-arm64.dmg](https://github.com/AnH0ang/datenstrecke/releases/latest/download/datenstrecke-mac-arm64.dmg) from the newest release on GitHub.
1. Open the file, and drag **datenstrecke** onto **Applications**.
1. Open **datenstrecke** in your **Applications** folder. macOS says that it can't verify the app. Close the message, and don't move the app to the trash.
1. Open **System Settings**, click **Privacy & Security**, and scroll down to **Security**.
1. Next to the message about datenstrecke, click **Open Anyway**, and confirm it.

From then on, the app opens like any other.

:::note[Why macOS warns you]

The app isn't registered with Apple, which costs its developers money each year. So macOS can't tell you who made it, and Apple hasn't checked it. Download it only from the [releases of datenstrecke](https://github.com/AnH0ang/datenstrecke/releases). On a Mac that your company manages, **Open Anyway** may be missing. Then use the Studio in your browser.

:::

## Connect to a server

1. In the **Address** field, enter the address of the server, such as `datenstrecke.example.com`. For a stack on your own computer, enter `localhost:8080`.
1. Click **Connect**.
1. Sign in as you do in the browser.

The app opens this server again the next time. To add another one, click **Connect to a Server…** in the **Servers** menu. Each server has a window and a sign-in of its own.

A server on another computer needs an address with `https://`, and a certificate that your Mac trusts.

## Update the app

The app doesn't update itself. To get a new version, quit the app, and [install it](#install-the-app) again over the old one. macOS asks you to allow each version that you download. Your servers stay in the list.

You rarely need to, because the Studio comes from the server and is always as new as the server is.
