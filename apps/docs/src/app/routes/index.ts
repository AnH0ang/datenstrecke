import { createFileRoute } from "@tanstack/react-router";

import { movedAnswer } from "@/pages/moved";

/** The marketing page takes this place. Until then, the site opens with the documentation. */
export const Route = createFileRoute("/")({ server: { handlers: { GET: movedAnswer } } });
