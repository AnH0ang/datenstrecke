import { RotateCcwIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Page, PageHeader } from "@/shared/kit";
import { DEFAULT_APPEARANCE, setAppearance, useCustomized } from "@/shared/lib/appearance";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";

import { CODE_FONTS, CORNERS, DENSITIES, FONTS, MODES, OUTLINES, PALETTES, TEXT_SIZES } from "../model/options";
import { AccentPicker } from "./AccentPicker";
import { ModePicture } from "./ModePicture";
import { PalettePicture } from "./PalettePicture";
import { Pictures } from "./Pictures";
import { Preview } from "./Preview";
import { Segments } from "./Segments";
import { Setting } from "./Setting";

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <Card className="gap-5 py-5">
    <CardHeader className="px-5">
      <CardTitle>
        <h2>{title}</h2>
      </CardTitle>
    </CardHeader>
    <CardContent className="space-y-6 px-5">{children}</CardContent>
  </Card>
);

export function AppearancePage() {
  const customized = useCustomized();
  return (
    <Page>
      <PageHeader
        title="Appearance"
        description="How the Studio looks for you. A change applies at once and stays in this browser."
        actions={
          <Button size="sm" variant="outline" disabled={!customized} onClick={() => setAppearance(DEFAULT_APPEARANCE)}>
            <RotateCcwIcon /> Reset to default
          </Button>
        }
      />
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <Section title="Colors">
            <Setting title="Mode">
              {(label) => (
                <Pictures
                  setting="mode"
                  options={MODES}
                  picture={(mode) => <ModePicture mode={mode} />}
                  className="grid-cols-3 gap-4"
                  {...label}
                />
              )}
            </Setting>
            <Setting title="Theme" description="Each has a light and a dark half. The mode decides which one you see.">
              {(label) => (
                <Pictures
                  setting="palette"
                  options={PALETTES}
                  picture={(palette) => <PalettePicture palette={palette} />}
                  className="grid-cols-2 gap-4 sm:grid-cols-3"
                  {...label}
                />
              )}
            </Setting>
            <Setting title="Accent" description="For buttons, and for what is selected.">
              {(label) => <AccentPicker {...label} />}
            </Setting>
          </Section>
          <Section title="Text">
            <Setting title="Interface font">
              {(label) => (
                <Pictures
                  setting="font"
                  options={FONTS}
                  picture={(font) => (
                    <span data-font={font} className="grid h-full place-items-center font-sans text-2xl font-medium">
                      Ag
                    </span>
                  )}
                  className="grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-5"
                  {...label}
                />
              )}
            </Setting>
            <Setting title="Code font" description="For code, tables and the names of nodes and columns.">
              {(label) => (
                <Pictures
                  setting="codeFont"
                  options={CODE_FONTS}
                  picture={(font) => (
                    <span
                      data-code-font={font}
                      className="grid h-full place-items-center font-mono text-base font-medium"
                    >
                      {"0O => {}"}
                    </span>
                  )}
                  className="grid-cols-2 gap-4 xl:grid-cols-4"
                  {...label}
                />
              )}
            </Setting>
            <Setting title="Text size" description="The room around the text grows along." beside>
              {(label) => <Segments setting="textSize" options={TEXT_SIZES} {...label} />}
            </Setting>
          </Section>
          <Section title="Shape">
            <Setting title="Density" description="Compact fits more rows on the screen." beside>
              {(label) => <Segments setting="density" options={DENSITIES} {...label} />}
            </Setting>
            <Setting title="Corners" beside>
              {(label) => <Segments setting="corners" options={CORNERS} {...label} />}
            </Setting>
            <Setting title="Outlines" description="Fine lines come with pale shadows." beside>
              {(label) => <Segments setting="outlines" options={OUTLINES} {...label} />}
            </Setting>
          </Section>
        </div>
        <div className="lg:sticky lg:top-6">
          <Preview />
        </div>
      </div>
    </Page>
  );
}
