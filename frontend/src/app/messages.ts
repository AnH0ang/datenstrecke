import { toast } from "sonner";

const { error } = toast;

/**
 * An error stays until somebody closes it, and the same one again takes the place of the first. Every other message
 * goes by itself. The library has no setting for one kind of message, so this stands in front of its function.
 */
toast.error = (message, options) =>
  error(message, {
    id: [message, options?.description].filter((part) => typeof part === "string").join("\n"),
    duration: Infinity,
    closeButton: true,
    ...options,
  });
