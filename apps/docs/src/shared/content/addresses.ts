/** The picture that a chat or a social network shows beside a link to a page. */
export const pictureAddress = (slugs: string[]) => ["/og/docs", ...slugs, "image.webp"].join("/");

/** What the browser asks for when a reader goes to a page. */
export const dataAddress = (slugs: string[]) => `${["/docs", ...slugs].join("/")}.json`;
