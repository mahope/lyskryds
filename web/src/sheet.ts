// Bundarkets tre stop, målt fra skærmens underkant.
export type SheetSize = "collapsed" | "half" | "full";
const sizes: SheetSize[] = ["collapsed", "half", "full"];
type Heights = Record<SheetSize, number>;

export function sheetHeights(collapsed: number, viewport: number, reserve: number): Heights {
  const full = Math.max(collapsed, viewport - reserve);
  return { collapsed, half: Math.min(full, Math.max(collapsed, viewport / 2)), full };
}

export function snapSheet(height: number, heights: Heights): SheetSize {
  return sizes.reduce((best, size) =>
    Math.abs(heights[size] - height) < Math.abs(heights[best] - height) ? size : best);
}

export function nextSheet(size: SheetSize): SheetSize {
  return sizes[(sizes.indexOf(size) + 1) % sizes.length];
}

/** Håndtaget er også en almindelig knap: Enter og mellemrum skifter stop. */
export function setupSheet() {
  const panel = document.getElementById("panel")!;
  const header = panel.querySelector<HTMLElement>(".masthead")!;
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
      if (next === "collapsed" && body.contains(document.activeElement)) toggle.focus();
      body.hidden = next === "collapsed";
      if (body.hidden) panel.scrollTop = 0;
      panel.style.setProperty("--sheet-height", `${heights()[next]}px`);
    } else {
      body.hidden = false;
      panel.style.removeProperty("--sheet-height");
    }
    toggle.setAttribute("aria-expanded", String(next !== "collapsed"));
    const label = { collapsed: "Vis", half: "Udvid", full: "Skjul" }[next];
    toggle.querySelector("span")!.textContent = label;
    toggle.setAttribute("aria-label", { collapsed: "Vis halvt bundark", half: "Vis helt bundark", full: "Skjul bundarket" }[next]);
  }

  toggle.addEventListener("click", (e) => {
    if (suppressClick && e.detail !== 0) { suppressClick = false; return; }
    apply(nextSheet(size), true);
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
    drag = null;
    if (moved) {
      suppressClick = true;
      apply(cancelled ? size : snapSheet(panel.getBoundingClientRect().height, heights()), true);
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
