import { Button } from "@datenstrecke/ui/components/button";
import { Kbd } from "@datenstrecke/ui/components/kbd";
import { cn } from "cn";
import { useSearchContext } from "fumadocs-ui/contexts/search";
import { SearchIcon } from "lucide-react";

type SearchButtonProps = { className?: string };

export function SearchButton({ className }: SearchButtonProps) {
  const { setOpenSearch } = useSearchContext();
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label="Search"
      aria-haspopup="dialog"
      onClick={() => setOpenSearch(true)}
      className={className}
    >
      <SearchIcon />
    </Button>
  );
}

/** Looks like a field, and opens the search. */
export function SearchField({ className }: SearchButtonProps) {
  const { hotKey, setOpenSearch } = useSearchContext();
  return (
    <Button
      variant="outline"
      size="sm"
      aria-haspopup="dialog"
      onClick={() => setOpenSearch(true)}
      className={cn("justify-start font-medium text-muted-foreground", className, "rounded-md")}
    >
      <SearchIcon />
      Search
      <span className="ms-auto flex gap-1">
        {hotKey.map(({ display }, index) => (
          <Kbd key={index}>{display}</Kbd>
        ))}
      </span>
    </Button>
  );
}
