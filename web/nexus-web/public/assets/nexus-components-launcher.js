(() => {
  "use strict";
  const link = document.getElementById("nexus-component-launcher");
  if (!link) return;
  const refresh = async () => {
    try {
      const response = await fetch("/api/v1/auth/me", {
        credentials: "same-origin", cache: "no-store", redirect: "error",
        headers: { Accept: "application/json" }
      });
      const user = response.ok ? await response.json() : null;
      const show = user && user.role === "owner";
      link.hidden = !show;
    } catch {
      link.hidden = true;
    }
  };
  window.setInterval(refresh, 4000);
  refresh();
})();
