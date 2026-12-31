import { Link } from "@tanstack/react-router";

import { FEATURES } from "../model/features";
import { Screenshot } from "./Screenshot";

export function Features() {
  return (
    <section className="wrap py-24 sm:py-32">
      <h2 className="title">More to explore</h2>
      <ul className="mt-12 grid grid-cols-1 gap-x-8 gap-y-14 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(({ title, text, page, picture, crop }) => (
          <li key={title} className="group relative">
            <Screenshot
              picture={picture}
              alt=""
              crop={crop}
              className="aspect-3/2 shadow-md transition-[translate,box-shadow] group-focus-within:translate-0.5 group-focus-within:shadow-sm group-hover:translate-0.5 group-hover:shadow-sm motion-reduce:transition-none"
            />
            <h3 className="mt-6 text-xl font-bold tracking-tight">
              {/* The whole card leads there, and a screen reader hears only the title. */}
              <Link
                to="/docs/$/"
                params={{ _splat: page }}
                className="outline-none after:absolute after:-inset-2 after:rounded-lg focus-visible:after:ring-2 focus-visible:after:ring-ring"
              >
                {title}
              </Link>
            </h3>
            <p className="mt-2 leading-relaxed text-pretty text-muted-foreground">{text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
