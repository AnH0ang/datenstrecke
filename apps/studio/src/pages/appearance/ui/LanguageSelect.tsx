import { Trans } from "@lingui/react/macro";

import { languageChoose, languageChosen, LANGUAGES } from "@/shared/i18n";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

/** A select can't have an empty value. */
const BROWSER = "browser";

/** The language of the interface. Each stands in its own language, so that everybody finds theirs. */
export const LanguageSelect = (label: { "aria-labelledby": string }) => (
  <Select value={languageChosen() || BROWSER} onValueChange={(value) => languageChoose(value === BROWSER ? "" : value)}>
    <SelectTrigger className="min-w-48" {...label}>
      <SelectValue />
    </SelectTrigger>
    <SelectContent>
      <SelectItem value={BROWSER}>
        <Trans>As in the browser</Trans>
      </SelectItem>
      {Object.entries(LANGUAGES).map(([code, { name }]) => (
        <SelectItem key={code} value={code} lang={code}>
          {name}
        </SelectItem>
      ))}
    </SelectContent>
  </Select>
);
