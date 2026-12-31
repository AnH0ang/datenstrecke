import cronstrue from "cronstrue";
import "cronstrue/locales/de";
import "cronstrue/locales/es";
import "cronstrue/locales/vi";

import { language } from "@/shared/i18n";

/** What a cron expression means, or nothing if it means nothing. */
export function inWords(cron: string): string | null {
  try {
    const options = { locale: language, use24HourTimeFormat: true, throwExceptionOnParseError: true };
    // Its Vietnamese says "on 1 day of the month" for the first one, in every other language it says "on day 1".
    return cronstrue.toString(cron, options).replace(/vào ([\d và,]+) ngày trong tháng/, "vào ngày $1 trong tháng");
  } catch {
    return null;
  }
}
