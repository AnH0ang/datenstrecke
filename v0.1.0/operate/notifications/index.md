A failed run should reach a person. A project sends notifications about what happens in `prod` to channels that you set up: Slack, a webhook, or email. The channels are stored on the server. The rule that says when to use them is part of the manifest.

[![The Notifications settings page with the webhook channel ml-alerts and the rule that sends a message when a run or a check fails](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/notifications.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/notifications.png>)

## Add a channel

1. Go to **Settings** \> **Notifications**.
2. Click **Add channel**.
3. Enter a name, such as `ml-alerts`. The manifest refers to the channel by this name.
4. Choose a kind and enter where the messages go:

   | Kind | Goes to |
   | --- | --- |
   | **Slack** | The address of an incoming webhook of a Slack app. |
   | **Webhook** | Any HTTP address. It receives a JSON document. |
   | **E-mail** | An email address. |
5. Click **Save**.
6. To check that the channel works, click **Test** in its row.

Whoever has the address of a webhook can post to it. The Studio stores the address encrypted and shows only its host.

> [!NOTE]
>
> Email channels use the mail settings of the server. The Docker Compose deployment doesn't configure a mail server, so use Slack or a webhook unless your administrator has set one up.

## Choose when to send

1. On the same page, under **Send when something happens in prod**, select the events.
2. Under **To**, select the channels.
3. [Publish the branch](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/publish/index.md>).

The Studio saves each change to the rule at once, as a commit to the manifest on your branch. `prod` follows the rule after you publish.

In the manifest, the rule looks like this:

datenstrecke.yaml

```yaml
notify:
  when: [run_failed, check_failed]
  to: [ml-alerts]
```

| Event in the Studio | Value in `when` |
| --- | --- |
| **A run fails** | `run_failed` |
| **A check fails** | `check_failed` |
| **A snapshot waits for an approval** | `approval_waiting` |
| **A run succeeds** | `run_succeeded` |

Only events of `prod` are sent. A build on a branch never notifies anybody.

If the rule names a channel that doesn't exist on the server, the page marks it, and no message is sent to it.

## What a webhook receives

A channel of the kind **Webhook** receives an HTTP POST request with a JSON body:

```json
{
  "title": "churn: a run failed in prod",
  "text": "Run 01a2b2a0-4649-72b8-acea-517a6fcb6940, started by trigger weekly_scores\nscore_customers: The model needs the columns recency_bucket",
  "event": "run_failed",
  "project": "churn",
  "run": "01a2b2a0-4649-72b8-acea-517a6fcb6940",
  "node": "",
  "environment": "prod"
}
```

The `text` lists each failed step with its error. The `node` field names the dataset that waits, for the event `approval_waiting`, and is empty otherwise.

Because the body names the event and the project, a webhook can also start something, such as a retraining when a drift check fails.

## When a message doesn't arrive

A notification never fails a run. If a message can't be delivered, the **Last message** column of the channel shows the error. Fix the address, and click **Test** to try again.

## Related pages

- See the [manifest reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/manifest/index.md#notify>) for the fields of the rule.
- See [Approve a snapshot](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/approvals/index.md>) for the approval event.
