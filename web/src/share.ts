type ShareNavigator = {
  share?: (data: ShareData) => Promise<void>;
  clipboard?: Pick<Clipboard, "writeText">;
};

export async function shareRoute(nav: ShareNavigator, data: ShareData & { url: string }):
  Promise<"shared" | "copied" | "cancelled" | "manual"> {
  if (nav.share) {
    try {
      await nav.share(data);
      return "shared";
    } catch (e) {
      if ((e as Error)?.name === "AbortError") return "cancelled";
    }
  }
  try {
    if (nav.clipboard) {
      await nav.clipboard.writeText(data.url);
      return "copied";
    }
  } catch {
    // Udklipsholderen kan være blokeret af browserens tilladelser.
  }
  return "manual";
}
