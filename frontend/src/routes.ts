export type AppRoute =
  | { kind: "portfolio" }
  | { kind: "theses"; slug: string | null }
  | { kind: "add"; tab: "library" | "ingest" }
  | { kind: "routines" }
  | { kind: "closed" }
  | { kind: "settings" }
  | { kind: "public-thesis"; slug: string }
  | { kind: "public-portfolio"; handle: string };

const SLUG = "[a-z0-9]+(?:-[a-z0-9]+)*";

export function parsePath(pathname: string): AppRoute {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/" || path === "/portfolio") return { kind: "portfolio" };
  if (path === "/theses") return { kind: "theses", slug: null };
  const thesisMatch = path.match(new RegExp(`^/theses/(${SLUG})$`));
  if (thesisMatch) return { kind: "theses", slug: thesisMatch[1] };
  if (path === "/add" || path === "/add/library") return { kind: "add", tab: "library" };
  if (path === "/add/ingest") return { kind: "add", tab: "ingest" };
  if (path === "/routines") return { kind: "routines" };
  if (path === "/closed") return { kind: "closed" };
  if (path === "/settings") return { kind: "settings" };
  const publicThesis = path.match(new RegExp(`^/t/(${SLUG})$`));
  if (publicThesis) return { kind: "public-thesis", slug: publicThesis[1] };
  const publicHandle = path.match(new RegExp(`^/p/(${SLUG})$`));
  if (publicHandle) return { kind: "public-portfolio", handle: publicHandle[1] };
  return { kind: "portfolio" };
}

export function pathFor(route: AppRoute): string {
  if (route.kind === "portfolio") return "/portfolio";
  if (route.kind === "theses") return route.slug ? `/theses/${route.slug}` : "/theses";
  if (route.kind === "add") return route.tab === "ingest" ? "/add/ingest" : "/add/library";
  if (route.kind === "routines") return "/routines";
  if (route.kind === "closed") return "/closed";
  if (route.kind === "settings") return "/settings";
  if (route.kind === "public-thesis") return `/t/${route.slug}`;
  return `/p/${route.handle}`;
}

export function canonicalPath(pathname: string): string | null {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/" || path === "/add") return pathFor(parsePath(path));
  return null;
}
