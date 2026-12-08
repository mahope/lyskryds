import type * as maplibregl from "maplibre-gl";

export function setupRoute(_map: maplibregl.Map): void {
  document.getElementById("route")!.hidden = true;
}
