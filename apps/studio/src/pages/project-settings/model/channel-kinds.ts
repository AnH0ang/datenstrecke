import { t } from "@lingui/core/macro";
import {
  type LucideIcon,
  MailIcon,
  MessageSquareIcon,
  MessagesSquareIcon,
  UsersRoundIcon,
  WebhookIcon,
} from "lucide-react";

export type ChannelKind = "slack" | "teams" | "discord" | "webhook" | "email";

type Kind = {
  label: string;
  icon: LucideIcon;
  /** Of a webhook: what its address looks like, and where a person finds it. */
  example?: string;
  help?: string;
};

export const CHANNEL_KINDS: Record<ChannelKind, Kind> = {
  slack: {
    label: "Slack",
    icon: MessageSquareIcon,
    example: "https://hooks.slack.com/services/…",
    help: t`An incoming webhook of a Slack app.`,
  },
  teams: {
    label: t`Teams`,
    icon: UsersRoundIcon,
    example: "https://….api.powerplatform.com/…/workflows/…",
    help: t`The webhook of a workflow in Microsoft Teams that posts to a channel or a chat.`,
  },
  discord: {
    label: "Discord",
    icon: MessagesSquareIcon,
    example: "https://discord.com/api/webhooks/…",
    help: t`A webhook from the integrations of a Discord channel.`,
  },
  webhook: {
    label: t`Webhook`,
    icon: WebhookIcon,
    example: "https://example.com/hook",
    help: t`Any address that takes JSON. It may also start something, such as a retraining when data drifts.`,
  },
  email: { label: t`E-mail`, icon: MailIcon },
};
