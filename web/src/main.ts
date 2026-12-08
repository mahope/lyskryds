export {};
const statusEl = document.getElementById("status")!;
fetch("/api/health")
  .then((r) => r.json())
  .then((h) => {
    statusEl.textContent = `Det virker. API: ${h.status}, data: ${h.region ?? "ingen endnu"}.`;
  })
  .catch(() => {
    statusEl.textContent = "Siden virker, men API'et svarer ikke.";
  });
