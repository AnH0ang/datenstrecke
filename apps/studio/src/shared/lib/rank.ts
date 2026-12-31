/** Real matches only: a word that starts with the text first, then one that contains it. */
export const rank = (value: string, search: string, keywords: string[] = []) => {
  const text = `${value} ${keywords.join(" ")}`.toLowerCase();
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.every((word) => text.includes(word))) return 0;
  const starts = [text, ...text.split(/[\s_./:-]+/)];
  return words.every((word) => starts.some((part) => part.startsWith(word))) ? 1 : 0.5;
};
