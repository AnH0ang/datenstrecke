import { Link } from "@tanstack/react-router";

import { Badge } from "@datenstrecke/ui/components/badge";

/** The tags of a dataset. Each leads to all datasets that have it. */
export const TagLinks = ({ project, env, tags }: { project: string; env: string; tags: string[] }) => (
  <span className="flex flex-wrap gap-1">
    {tags.map((tag) => (
      <Badge key={tag} variant="secondary" className="relative font-normal" asChild>
        <Link to="/projects/$project/datasets" params={{ project }} search={{ env, tag }}>
          {tag}
        </Link>
      </Badge>
    ))}
  </span>
);
