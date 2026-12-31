import { Button } from "@datenstrecke/ui/components/button";
import { Link } from "@tanstack/react-router";

export const NotFound = () => (
  <main className="m-auto flex max-w-md flex-col items-center gap-5 p-8 text-center">
    <h1 className="text-4xl font-extrabold tracking-tight">There is no such page</h1>
    <p className="text-muted-foreground">
      The address may be wrong, or the page has moved. The search knows all of them.
    </p>
    <Button asChild>
      <Link to="/docs/$/" params={{ _splat: "" }}>
        Go to the documentation
      </Link>
    </Button>
  </main>
);
