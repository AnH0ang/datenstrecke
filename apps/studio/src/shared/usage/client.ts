import { i18n } from "@lingui/core";
import type { PostHog, PostHogConfig } from "posthog-js/dist/module.full.no-external";
import { useCallback, useSyncExternalStore } from "react";
import { create } from "zustand";

import { attributeClean, eventClean, type Known, placeOf } from "./clean";

export type Target = { token: string; host: string };
export type Person = { id: string; email: string; name: string };

/** Set while the person agrees. Without it nothing leaves, whatever the library still has to say. */
let agreed: Person | undefined;
const useClient = create<{ client: PostHog | null }>(() => ({ client: null }));

/** Whether a text is in the catalog, and so none that somebody has entered. */
const own = (text: string) =>
  Object.values(i18n.messages).some((message) =>
    Array.isArray(message) ? message.length === 1 && message[0] === text : message === text,
  );

function settings({ host }: Target, known: Known): Partial<PostHogConfig> {
  return {
    api_host: host,
    defaults: "2026-08-30",
    persistence: "localStorage",
    person_profiles: "identified_only",
    // Where somebody came from. The library also sends it with its requests for flags, which `before_send` never sees.
    save_referrer: false,
    save_campaign_params: false,
    before_send: (event) => (agreed && event ? eventClean(event, known) : null),
    capture_exceptions: {
      capture_unhandled_errors: true,
      capture_unhandled_rejections: true,
      capture_console_errors: false,
    },
    // Texts are sorted out in `eventClean`, which knows the ones of the Studio.
    mask_all_element_attributes: true,
    session_recording: {
      maskAllInputs: true,
      maskTextSelector: "*",
      maskAttributeFn: attributeClean,
      // A notebook runs in a frame of its own and draws rows as pictures.
      blockSelector: "iframe, img, canvas, video, object, embed",
      captureCanvas: { recordCanvas: false },
      captureJsonLd: false,
      recordHeaders: false,
      recordBody: false,
      // It also gets the address of the page. A request to the API is left out, because its address has names.
      maskCapturedNetworkRequestFn: (request) =>
        request.name?.includes("/api/") ? null : { ...request, name: placeOf(request.name ?? "/", known) },
    },
    // The console can hold anything. The project at PostHog could still turn its logs on, so none gets through.
    enable_recording_console_log: false,
    logs: { captureConsoleLogs: false, beforeSend: () => null },
    capture_performance: { network_timing: false },
    // Everything comes from this server and in the version of the lockfile. No code is loaded from PostHog.
    disable_external_dependency_loading: true,
    disable_web_experiments: true,
    disable_conversations: true,
  };
}

/** Load PostHog and follow a person who has agreed. A second call for the same person changes nothing. */
export async function usageStart(target: Target, person: Person, pattern: Known["pattern"]) {
  agreed = person;
  const { posthog } = await import("posthog-js/dist/module.full.no-external");
  // They can have changed their mind while it was loading.
  if (agreed !== person) return;
  if (!posthog.__loaded) posthog.init(target.token, settings(target, { origin: window.location.origin, pattern, own }));
  // Somebody else has used this browser before.
  if (posthog._isIdentified() && posthog.get_distinct_id() !== person.id) posthog.reset(true);
  posthog.identify(person.id, { email: person.email, name: person.name });
  useClient.setState({ client: posthog });
}

/**
 * Stop, and take away what PostHog has left in this browser. Answers whether it was running: its code is then still
 * there and could write again, until the page is loaded anew.
 */
export function usageStop({ token }: Target): boolean {
  const ran = agreed !== undefined;
  agreed = undefined;
  useClient.setState({ client: null });
  for (const storage of [localStorage, sessionStorage])
    for (const key of Object.keys(storage)) if (key.includes(token)) storage.removeItem(key);
  return ran;
}

/** For an error that something else has caught already, such as the page that stands in for a broken one. */
export function errorReport(error: unknown) {
  if (error instanceof Error) useClient.getState().client?.captureException(error);
}

/**
 * The value of a feature flag, or `otherwise`: until PostHog has answered, for whoever has not agreed, and on every
 * installation without PostHog. So `otherwise` is what most people get. A flag hides something, it protects nothing.
 */
export function useFlag(name: string, otherwise: boolean): boolean;
export function useFlag(name: string, otherwise: string): string;
export function useFlag(name: string, otherwise: boolean | string): boolean | string {
  const client = useClient((state) => state.client);
  const subscribe = useCallback((changed: () => void) => client?.onFeatureFlags(changed) ?? (() => {}), [client]);
  const value = useSyncExternalStore(subscribe, () => client?.getFeatureFlag(name));
  return typeof value === typeof otherwise ? (value as boolean | string) : otherwise;
}
