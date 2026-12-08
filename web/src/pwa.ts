// Kun produktionsbygget har en service worker; Vites udviklingsserver skal ikke caches.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(error => {
      console.warn("Appen kunne ikke gøres klar til brug uden net.", error);
    });
  });
}
