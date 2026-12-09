// Bundarkets tre stop, målt fra skærmens underkant.
export type SheetSize = "collapsed" | "half" | "full";
const sizes: SheetSize[] = ["collapsed", "half", "full"];
type Heights = Record<SheetSize, number>;

/** Mindste bundark: håndtaget (44 px) og lidt luft skal altid kunne ses og trykkes. */
export const MIN_SHEET = 64;

export function sheetHeights(collapsed: number, viewport: number, reserve: number): Heights {
  // Kortreserven må aldrig æde bundarket helt: den viger for minimumshøjden.
  const full = Math.max(Math.min(MIN_SHEET, viewport), viewport - reserve);
  collapsed = Math.min(collapsed, full);
  return { collapsed, half: Math.min(full, Math.max(collapsed, viewport / 2)), full };
}

export function snapSheet(height: number, heights: Heights): SheetSize {
  return sizes.reduce((best, size) =>
    Math.abs(heights[size] - height) < Math.abs(heights[best] - height) ? size : best);
}

export function nextSheet(size: SheetSize, heights?: Heights): SheetSize {
  if (heights && (heights.half === heights.collapsed || heights.half === heights.full)) {
    return size === "collapsed" ? "full" : "collapsed";
  }
  return sizes[(sizes.indexOf(size) + 1) % sizes.length];
}

/** Håndtaget er også en almindelig knap: Enter og mellemrum skifter stop. */
export function setupSheet() {
  const panel = document.getElementById("panel")!;
  const header = panel.querySelector<HTMLElement>(".panel-header")!;
  const toggle = document.getElementById("sheet-toggle") as HTMLButtonElement;
  const body = document.getElementById("panel-body")!;
  const mobile = window.matchMedia("(max-width: 720px)");
  let size: SheetSize = "half";
  let lastOpen: SheetSize = "half";
  let drag: { id: number; y: number; height: number; moved: boolean } | null = null;
  let suppressClick = false;

  function heights() {
    const style = getComputedStyle(panel);
    const collapsed = header.offsetHeight + parseFloat(style.paddingBottom);
    // Kortets øverste kontroller skal kunne bruges også ved fuld højde.
    const reserve = parseFloat(style.getPropertyValue("--sheet-reserve")) || 132;
    const bar = document.getElementById("opland-bar")!;
    const hint = document.getElementById("pick-hint")!;
    return sheetHeights(collapsed, parseFloat(style.maxHeight),
      reserve + (bar.hidden ? 0 : bar.offsetHeight + 8) + (hint.classList.contains("is-on") ? hint.offsetHeight : 0));
  }

  function apply(next: SheetSize, animate = false) {
    size = next;
    if (next !== "collapsed") lastOpen = next;
    panel.classList.toggle("sheet-animate", animate);
    if (mobile.matches) {
      const stops = heights();
      // På korte skærme skal også masthead kunne rulles væk.
      panel.classList.toggle("sheet-compact", stops[next] < header.offsetHeight + 44);
      if (next === "collapsed" && body.contains(document.activeElement)) toggle.focus();
      body.hidden = next === "collapsed";
      if (body.hidden) panel.scrollTop = 0;
      panel.style.setProperty("--sheet-height", `${stops[next]}px`);
    } else {
      body.hidden = false;
      panel.style.removeProperty("--sheet-height");
    }
    toggle.setAttribute("aria-expanded", String(next !== "collapsed"));
    const nextStop = nextSheet(next, mobile.matches ? heights() : undefined);
    const label = { collapsed: "Skjul", half: "Vis", full: next === "collapsed" ? "Vis" : "Udvid" }[nextStop];
    toggle.querySelector("span")!.textContent = label;
    toggle.setAttribute("aria-label", { collapsed: "Skjul bundarket", half: "Vis halvt bundark", full: "Vis helt bundark" }[nextStop]);
  }

  toggle.addEventListener("click", (e) => {
    if (suppressClick && e.detail !== 0) { suppressClick = false; return; }
    apply(nextSheet(size, mobile.matches ? heights() : undefined), true);
  });
  toggle.addEventListener("pointerdown", (e) => {
    if (!mobile.matches || !e.isPrimary || e.button !== 0 || drag) return;
    suppressClick = false;
    drag = { id: e.pointerId, y: e.clientY, height: panel.getBoundingClientRect().height, moved: false };
    toggle.setPointerCapture(e.pointerId);
  });
  toggle.addEventListener("pointermove", (e) => {
    if (!drag || drag.id !== e.pointerId) return;
    const delta = drag.y - e.clientY;
    if (!drag.moved && Math.abs(delta) < 6) return;
    drag.moved = true;
    panel.classList.remove("sheet-animate");
    body.hidden = false;
    const limits = heights();
    panel.style.setProperty("--sheet-height", `${Math.max(limits.collapsed, Math.min(limits.full, drag.height + delta))}px`);
  });
  function finish(e: PointerEvent, cancelled: boolean) {
    if (!drag || drag.id !== e.pointerId) return;
    const moved = drag.moved;
    const up = e.clientY < drag.y;
    drag = null;
    if (moved) {
      suppressClick = true;
      const stops = heights();
      const target = stops.full === stops.collapsed ? (up ? "full" : "collapsed") : snapSheet(panel.getBoundingClientRect().height, stops);
      apply(cancelled ? size : target, true);
    }
  }
  toggle.addEventListener("pointerup", (e) => finish(e, false));
  toggle.addEventListener("pointercancel", (e) => finish(e, true));
  toggle.addEventListener("lostpointercapture", (e) => finish(e, true));

  const refresh = () => { if (!drag) apply(size); };
  mobile.addEventListener("change", refresh);
  window.addEventListener("resize", refresh);
  new ResizeObserver(refresh).observe(header);
  new ResizeObserver(refresh).observe(document.getElementById("opland-bar")!);
  new MutationObserver(refresh).observe(document.getElementById("pick-hint")!, { attributes: true, attributeFilter: ["class"] });
  apply(size);
  return (open: boolean) => apply(open ? lastOpen : "collapsed");
}
