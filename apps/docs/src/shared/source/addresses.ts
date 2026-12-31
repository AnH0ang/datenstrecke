import { getSlugs } from "fumadocs-core/source";

export const CONTENT = "content/docs";

/** The address of the page in a file below `content/docs`. */
export const pageAddress = (file: string) => ["/docs", ...getSlugs(file)].join("/");

/** The picture that a chat or a social network shows beside a link to a page. */
export const pictureAddress = (slugs: string[]) => ["/og/docs", ...slugs, "image.webp"].join("/");

/** What the browser asks for when a reader goes to a page. */
export const dataAddress = (file: string) => `${pageAddress(file)}.json`;
