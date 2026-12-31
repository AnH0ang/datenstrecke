const POPS = ["bg-pop-lilac", "bg-pop-lime", "bg-pop-orange", "bg-pop-indigo", "bg-pop-pink"];

/** Tells things that stand side by side apart. The colour has no meaning of its own. */
export const popAt = (index: number) => POPS[index % POPS.length] ?? "";
