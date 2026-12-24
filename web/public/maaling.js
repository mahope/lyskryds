// Vask af besøgstællingen (Umami). Adressen rummer brugerens start, mål og kortudsnit,
// og intet af det må sendes. Kører før trackeren, som får sit website-id herfra:
// kan filen ikke indlæses, sender trackeren derfor ingenting.
(() => {
  const title = document.title;
  const allowed = ["utm_source", "utm_medium", "utm_campaign", "ref"];
  let counted = false;

  const cleanUrl = value => {
    const url = new URL(value);
    if (url.origin !== location.origin) throw new Error("Fremmed adresse");
    const query = new URLSearchParams();
    for (const key of allowed) {
      const found = url.searchParams.get(key);
      if (found && /^[A-Za-z0-9_.-]{1,40}$/.test(found)) query.set(key, found);
    }
    return url.pathname + (query.size ? "?" + query : "");
  };

  const cleanReferrer = value => {
    if (!value) return "";
    try {
      const url = new URL(value, location.origin);
      if (url.origin === location.origin) return url.pathname;
      return /^https?:$/.test(url.protocol) ? url.origin + url.pathname : "";
    } catch {
      return "";
    }
  };

  window.umamiBeforeSend = (type, payload) => {
    // Siderne skifter aldrig uden genindlæsning, så én indlæsning er én sidevisning.
    // Alt senere er replaceState, når ruten eller kortudsnittet ændres.
    if (counted || type !== "event" || !payload || payload.name) return false;
    try {
      const { website, hostname, screen, language } = payload;
      const clean = { website, hostname, screen, language, title,
        url: cleanUrl(payload.url), referrer: cleanReferrer(payload.referrer) };
      counted = true;
      return clean;
    } catch {
      return false;
    }
  };
  window.umamiConfig = { websiteId: "736259e2-8bf9-42fe-b1ea-888d4701115d" };
})();
