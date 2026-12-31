import { STOPS } from "../model/stops";
import { PageLink } from "./PageLink";
import { Screenshot } from "./Screenshot";

/** The way of the data as a railway line, drawn like the wires and the nodes of the canvas. */
export function Line() {
  return (
    <section className="wrap py-24 sm:py-32">
      <h2 className="title max-w-[20ch]">From raw data to a report, on one line</h2>
      <p className="mt-5 max-w-[60ch] text-lg leading-relaxed text-pretty">
        <i lang="de">Daten</i> is German for data, and a <i lang="de">Strecke</i> is a stretch of railway line. These
        are its stops.
      </p>
      <ol className="mt-16 sm:mt-20">
        {STOPS.map(({ title, text, icon: Icon, color, picture, alt, crop, links }) => (
          <li
            key={title}
            className="stop relative grid grid-cols-[3rem_minmax(0,1fr)] gap-x-5 gap-y-7 lg:grid-cols-[3rem_minmax(0,22rem)_minmax(0,1fr)] lg:gap-x-8"
          >
            <span
              className={`on-bright flex size-12 items-center justify-center border shadow-sm ${color ? "rounded-md" : "rounded-full"}`}
              style={{ background: color ?? "var(--secondary-background)" }}
            >
              <Icon className="size-5 text-ink" aria-hidden />
            </span>
            <div className="lg:pt-1">
              <h3 className="text-2xl leading-tight font-bold tracking-tight sm:text-3xl">{title}</h3>
              <p className="mt-4 leading-relaxed text-pretty">{text}</p>
              <p className="mt-5 flex flex-wrap gap-x-5 gap-y-2">
                {links.map(({ page, label }) => (
                  <PageLink key={page} page={page}>
                    {label}
                  </PageLink>
                ))}
              </p>
            </div>
            <Screenshot
              picture={picture}
              alt={alt}
              crop={crop}
              className="col-span-full aspect-4/3 shadow-lg sm:aspect-3/2 lg:col-span-1"
            />
          </li>
        ))}
      </ol>
    </section>
  );
}
