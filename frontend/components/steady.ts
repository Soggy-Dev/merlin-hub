import { useCallback, useLayoutEffect, useRef } from "react";

/**
 * One function for the whole life of a component that always does what the latest render says.
 * Use it instead of useCallback for callbacks that depend on changing state: two of those that are remade at different
 * moments each keep the other's older render alive, with everything in it, and that chain never ends.
 */
export function useSteady<A extends unknown[], R>(latest: (...args: A) => R): (...args: A) => R {
  const now = useRef(latest);
  useLayoutEffect(() => { now.current = latest; });
  return useCallback((...args: A) => now.current(...args), []);
}
