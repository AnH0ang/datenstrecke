import { Button } from "@datenstrecke/ui/components/button";
import { useTheme } from "fumadocs-ui/provider/base";
import { MoonIcon, SunIcon } from "lucide-react";

/** Goes between light and dark. Before somebody clicks it, the system decides. */
export function ThemeButton() {
  const { resolvedTheme, setTheme } = useTheme();
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label="Switch between light and dark"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
    >
      <SunIcon className="dark:hidden" />
      <MoonIcon className="hidden dark:block" />
    </Button>
  );
}
