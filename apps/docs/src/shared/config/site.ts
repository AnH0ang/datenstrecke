/** Where GitHub Pages serves the site. */
export const SITE = "https://datenstrecke.com";
export const REPOSITORY = "https://github.com/AnH0ang/datenstrecke";
export const DEMO = "https://demo.datenstrecke.com";
/** For the imprint and the privacy policy. */
export const CONTACT = "hello@datenstrecke.com";
export const DOCS = "/docs";
/** The installation in the examples. */
export const INSTALLATION = "https://datenstrecke.example.com";

/** An address of the site for what the router does not build, such as a file. Vite knows the folder of the site. */
export const siteUrl = (path: string) => `${import.meta.env.BASE_URL.replace(/\/$/, "")}${path}`;

/** The other way round: what a request asks for, without the folder of the site. */
export function sitePath(request: Request) {
  const { pathname } = new URL(request.url);
  return pathname.startsWith(siteUrl("/")) ? pathname.slice(siteUrl("").length) : pathname;
}
