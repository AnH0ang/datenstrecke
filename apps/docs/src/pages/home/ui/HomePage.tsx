import { HomeLayout } from "fumadocs-ui/layouts/home";

import { layout } from "@/shared/ui";

import { Builds } from "./Builds";
import { Demo } from "./Demo";
import { Features } from "./Features";
import { Fit } from "./Fit";
import { Footer } from "./Footer";
import { Hero } from "./Hero";
import { Line } from "./Line";
import { Start } from "./Start";

const LINKS = [
  { text: "Documentation", url: "/docs" },
  { text: "Quickstart", url: "/docs/quickstart" },
];

/** The start page of the site. */
export function HomePage() {
  return (
    <HomeLayout {...layout} links={LINKS}>
      <Hero />
      <Line />
      <Builds />
      <Features />
      <Fit />
      <Start />
      <Demo />
      <Footer />
    </HomeLayout>
  );
}
