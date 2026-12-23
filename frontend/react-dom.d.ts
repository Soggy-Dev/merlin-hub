/** The one thing used of react-dom; its own types aren't installed. */
declare module "react-dom" {
  export function createPortal(children: import("react").ReactNode, container: Element | DocumentFragment, key?: string | null): import("react").ReactPortal;
}
