/** How long to wait before the live connection is tried again: 2.5 s at first, then longer, up to 20 s. Every failed try costs the browser memory that it never gives back. */
export const nextTry = (failed: number) => Math.min(20_000, 2500 * 2 ** failed);
