import { Footer } from "./components/Footer";
import { Header } from "./components/Header";
import { Builds } from "./sections/Builds";
import { Files } from "./sections/Files";
import { Hero } from "./sections/Hero";
import { Models } from "./sections/Models";
import { Operate } from "./sections/Operate";
import { Publish } from "./sections/Publish";
import { Questions } from "./sections/Questions";
import { Start } from "./sections/Start";

export function Page() {
  return (
    <>
      <a href="#main" className="absolute -top-20 left-4 z-20 border bg-card px-4 py-2 focus:top-4">
        Skip to the content
      </a>
      <Header />
      <main id="main">
        <Hero />
        <Files />
        <Builds />
        <Models />
        <Publish />
        <Operate />
        <Start />
        <Questions />
      </main>
      <Footer />
    </>
  );
}
