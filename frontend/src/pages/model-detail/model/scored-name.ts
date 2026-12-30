/** The name of a file that comes back with predictions: `customers.csv` becomes `customers-scored.csv`. */
export const scoredName = (name: string) => name.replace(/(\.[^.]+)?$/, (ending) => `-scored${ending.toLowerCase()}`);
