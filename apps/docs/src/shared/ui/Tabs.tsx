import { Tabs as Root, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import type { ComponentProps, ReactNode } from "react";

/** The tab that is not open stays in the page, so that a search engine and the search of the browser find its text. */
const Panel = (props: ComponentProps<typeof TabsContent>) => (
  <TabsContent forceMount {...props} className="min-w-0 data-[state=inactive]:hidden *:first:mt-0 *:last:mb-0" />
);

/** Tabs with text in them: `<Tabs items={["One", "Two"]}>`, and a `<Tab value="One">` for each. */
export const Tabs = ({ items, children }: { items: string[]; children: ReactNode }) => (
  <Root defaultValue={items[0]} className="my-6 gap-4">
    <TabsList className="not-prose max-w-full overflow-x-auto">
      {items.map((item) => (
        <TabsTrigger key={item} value={item}>
          {item}
        </TabsTrigger>
      ))}
    </TabsList>
    {children}
  </Root>
);

export const Tab = Panel;

/** Code blocks with a `tab`. The names are the ones that Fumadocs gives to the parts. */
export const codeTabs = {
  CodeBlockTabs: (props: ComponentProps<typeof Root>) => <Root {...props} className="my-6 gap-3" />,
  CodeBlockTabsList: (props: ComponentProps<typeof TabsList>) => (
    <TabsList {...props} className="not-prose max-w-full overflow-x-auto" />
  ),
  CodeBlockTabsTrigger: TabsTrigger,
  CodeBlockTab: Panel,
};
