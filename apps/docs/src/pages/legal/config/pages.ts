import { SITE, siteUrl } from "@/shared/config";
import { legalClient } from "@/shared/content";

/** The texts are in `content/legal`. */
export const PAGES = {
  imprint: { title: "Imprint", description: "Who runs datenstrecke.com and its demo, and how to reach them." },
  privacy: {
    title: "Privacy policy",
    description: "Which personal data datenstrecke.com and its demo process, what for, and what you can ask for.",
  },
};
export type LegalName = keyof typeof PAGES;

export function legalText(name: LegalName) {
  const text = legalClient.get(`${name}.mdx`);
  if (!text) throw new Error(`There is no text content/legal/${name}.mdx`);
  return text;
}

export const legalPreload = (name: LegalName) => legalText(name).preload();

export const legalHead = (name: LegalName) => ({
  meta: [
    { title: `${PAGES[name].title} - datenstrecke` },
    { name: "description", content: PAGES[name].description },
    // It has the address of a person. Whoever is on the site finds it, and search engines do not need it.
    ...(name === "imprint" ? [{ name: "robots", content: "noindex" }] : []),
  ],
  links: [{ rel: "canonical", href: `${SITE}${siteUrl(`/${name}`)}/` }],
});
