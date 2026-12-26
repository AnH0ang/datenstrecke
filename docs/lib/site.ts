/** Where the site is published. The path of the address is the base path of the production build. */
export const siteUrl = "https://anh0ang.github.io/datenstrecke";

export const basePath = process.env.NODE_ENV === "production" ? new URL(siteUrl).pathname.replace(/\/$/, "") : "";
