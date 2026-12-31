import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { RotateCcwIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Page, PageHeader } from "@/shared/kit";
import { DEFAULT_APPEARANCE, setAppearance, useCustomized } from "@/shared/lib/appearance";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

import { CODE_FONTS, CORNERS, DENSITIES, FONTS, MODES, OUTLINES, PALETTES, TEXT_SIZES } from "../model/options";
import { AccentPicker } from "./AccentPicker";
import { LanguageSelect } from "./LanguageSelect";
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
        title={t`Appearance`}
        description={t`How the Studio looks for you. A change applies at once and stays in this browser.`}
        actions={
          <Button variant="outline" disabled={!customized} onClick={() => setAppearance(DEFAULT_APPEARANCE)}>
            <RotateCcwIcon /> <Trans>Reset to default</Trans>
          </Button>
        }
      />
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <Section title={t`Language`}>
            <Setting
              title={t`Interface language`}
              description={t`For texts, dates and numbers. Loads the page again.`}
              beside
            >
              {(label) => <LanguageSelect {...label} />}
            </Setting>
          </Section>
          <Section title={t`Colors`}>
            <Setting title={t`Mode`}>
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
            <Setting
              title={t`Theme`}
              description={t`Each has a light and a dark half. The mode decides which one you see.`}
            >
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
            <Setting title={t`Accent`} description={t`For buttons, and for what is selected.`}>
              {(label) => <AccentPicker {...label} />}
            </Setting>
          </Section>
          <Section title={t`Text`}>
            <Setting title={t`Interface font`}>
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
            <Setting title={t`Code font`} description={t`For code, tables and the names of nodes and columns.`}>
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
            <Setting title={t`Text size`} description={t`The room around the text grows along.`} beside>
              {(label) => <Segments setting="textSize" options={TEXT_SIZES} {...label} />}
            </Setting>
          </Section>
          <Section title={t`Shape`}>
            <Setting title={t`Density`} description={t`Compact fits more rows on the screen.`} beside>
              {(label) => <Segments setting="density" options={DENSITIES} {...label} />}
            </Setting>
            <Setting title={t`Corners`} beside>
              {(label) => <Segments setting="corners" options={CORNERS} {...label} />}
            </Setting>
            <Setting title={t`Outlines`} description={t`Fine lines come with pale shadows.`} beside>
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
