const DOCS = "https://anh0ang.github.io/datenstrecke/docs/";

/** The address of a page of the documentation, such as `build/checks`, or of its start page. */
export const docsAddress = (page = "") => (page ? `${DOCS}${page}/` : DOCS);
