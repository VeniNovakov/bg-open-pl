/** Search helpers: case- and accent-insensitive, every word of the query must occur. */

export function fold(text: string | null | undefined): string {
  return (text ?? '')
    .toLowerCase()
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function matches(haystack: string | null | undefined, query: string): boolean {
  const text = fold(haystack);
  return fold(query)
    .split(' ')
    .filter(Boolean)
    .every((word) => text.includes(word));
}

/** The year of a meet slug or ISO date ("2012-09-15", "2012-09-15-2"), or '' if it has none. */
export function yearOf(slugOrDate: string | null | undefined): string {
  const m = /^(\d{4})-/.exec(slugOrDate ?? '');
  return m ? m[1] : '';
}
