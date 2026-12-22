/** What these routes give out is private to this computer, so a request that reached the server under any other name is refused. */
export function onlyHere(req: Request): Response | null {
  const host = (req.headers.get("host") ?? "").replace(/:\d+$/, "");
  return ["localhost", "127.0.0.1", "[::1]"].includes(host) ? null : new Response("Only available on this computer", { status: 403 });
}
