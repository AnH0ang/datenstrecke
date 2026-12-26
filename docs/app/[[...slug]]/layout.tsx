import { DocsLayout } from "fumadocs-ui/layouts/notebook";
import Image from "next/image";

import icon from "@/app/icon.svg";
import { source } from "@/lib/source";

const title = (
  <>
    <Image src={icon} alt="" className="size-6" />
    datenstrecke
  </>
);

export default function Layout({ children }: LayoutProps<"/[[...slug]]">) {
  return (
    <DocsLayout
      tree={source.getPageTree()}
      nav={{ title, mode: "top" }}
      tabMode="navbar"
      githubUrl="https://github.com/AnH0ang/datenstrecke"
    >
      {children}
    </DocsLayout>
  );
}
