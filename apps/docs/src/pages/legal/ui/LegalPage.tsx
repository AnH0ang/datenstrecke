import { HomeLayout } from "fumadocs-ui/layouts/home";
import { DocsBody } from "fumadocs-ui/layouts/notebook/page";
import { Suspense } from "react";

import { layout, LegalLinks, markdown } from "@/shared/ui";

import { type LegalName, legalText, PAGES } from "../config/pages";
import { Contact, Operator } from "./Operator";

const components = { ...markdown, Contact, Operator };

/** The imprint or the privacy policy. */
export function LegalPage({ name }: { name: LegalName }) {
  const Text = legalText(name).body;
  return (
    <HomeLayout {...layout} links={[{ text: "Documentation", url: "/docs" }]}>
      <article className="mx-auto w-full max-w-3xl px-5 py-12 sm:px-8 sm:py-16">
        <h1 className="mb-8 text-4xl font-extrabold tracking-tight">{PAGES[name].title}</h1>
        <DocsBody>
          <Suspense>
            <Text components={components} />
          </Suspense>
        </DocsBody>
        <LegalLinks className="mt-14 border-t pt-6" />
      </article>
    </HomeLayout>
  );
}
