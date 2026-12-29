/** Whether a report opens for editing, as a new one does, or on the whole screen. Nobody edits it there. */
export type ReportSearch = { edit?: boolean; full?: boolean };

export const reportSearchRead = (search: Record<string, unknown>): ReportSearch =>
  search.edit === true ? { edit: true } : search.full === true ? { full: true } : {};
