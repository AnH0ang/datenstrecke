import { Turnstile, type TurnstileInstance } from "@marsidev/react-turnstile";
import { type ReactNode, useRef, useState } from "react";

import { useSession } from "@/entities/session";
import { language } from "@/shared/i18n";

type Captcha = {
  /** Shows that a person asks. Empty where the installation has no captcha. */
  answer: string;
  /** Whether the form can be sent. */
  ready: boolean;
  /** Each answer counts once, so the next request needs another one. */
  renew: () => void;
  widget: ReactNode;
};

export function useCaptcha(): Captcha {
  const key = useSession().data?.captcha_site_key;
  const [answer, setAnswer] = useState("");
  const widget = useRef<TurnstileInstance>(null);
  return {
    answer,
    ready: !key || answer !== "",
    renew: () => {
      setAnswer("");
      widget.current?.reset();
    },
    widget: key ? (
      <Turnstile
        ref={widget}
        siteKey={key}
        onSuccess={setAnswer}
        onExpire={() => setAnswer("")}
        onError={() => setAnswer("")}
        options={{ language, size: "flexible" }}
      />
    ) : null,
  };
}
