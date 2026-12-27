"use strict";
(() => {
  const ROOT = new URL("./", document.currentScript.src);
  const byId = id => document.getElementById(id);
  const install = byId("pwa-install"), alerts = byId("pwa-alerts"), status = byId("pwa-status");
  const ALERT_KEY = "phci-job-alerts-v1", SEEN_KEY = "phci-seen-jobs-v1";
  let deferredPrompt = null, running = false, registration = null;
  const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const note = message => { if (status) status.textContent = message; };
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); return true; } catch { return false; } };
  const supportsSW = "serviceWorker" in navigator && window.isSecureContext;
  if (supportsSW) {
    navigator.serviceWorker.register(new URL("sw.js", ROOT), {scope: ROOT.pathname})
      .then(reg => { registration = reg; }).catch(() => {});
  }
  function updateInstall() {
    if (!install) return;
    install.hidden = standalone();
  }
  if (install) window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    deferredPrompt = event;
    updateInstall();
  });
  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    if (install) install.hidden = true;
    note("App installed. Open PH Careers from your home screen.");
  });
  if (install) {
    updateInstall();
    install.addEventListener("click", async () => {
      if (deferredPrompt) {
        const prompt = deferredPrompt;
        deferredPrompt = null;
        try {
          await prompt.prompt();
          const result = await prompt.userChoice;
          if (result.outcome === "accepted") note("Installation requested. Look for PH Careers on your home screen.");
          else note("You can install the app whenever you're ready.");
        } catch { note("Use your browser menu to install this app."); }
      } else {
        note("Android: Chrome menu ⋮ → Add to Home screen / Install app. iPhone: Safari Share → Add to Home Screen. Open in a supported browser if the option is missing.");
      }
    });
  }
  const enabled = () => read(ALERT_KEY) === "on";
  const updateAlerts = () => {
    if (!alerts) return;
    alerts.setAttribute("aria-pressed", String(enabled()));
    alerts.textContent = enabled() ? "Turn job alerts off" : "Enable job alerts";
  };
  async function checkJobs() {
    if (!alerts || !enabled() || running || document.hidden || !navigator.onLine) return;
    running = true;
    try {
      const response = await fetch(new URL("data/jobs.json", ROOT), {cache: "no-store"});
      if (!response.ok) throw Error("Jobs unavailable");
      const rows = await response.json();
      if (!Array.isArray(rows)) throw Error("Invalid jobs");
      const today = new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Kolkata", year:"numeric", month:"2-digit", day:"2-digit"}).format(new Date());
      const active = rows.filter(j => typeof j.id === "string" && j.status !== "archived" && (!j.deadline || j.deadline >= today));
      const ids = active.map(j => j.id);
      let previous = null;
      try { previous = JSON.parse(read(SEEN_KEY)); } catch {}
      if (!enabled()) return;
      const newJobs = Array.isArray(previous) ? active.filter(j => !previous.includes(j.id)) : [];
      if (!write(SEEN_KEY, JSON.stringify(ids))) {
        note("Job alerts require browser storage. Enable storage and try again.");
        return;
      }
      if (newJobs.length) {
        const message = newJobs.length + (newJobs.length === 1 ? " new verified job is" : " new verified jobs are") + " listed. Open Jobs for details.";
        note(message);
        if (registration && "Notification" in window && Notification.permission === "granted") {
          try {
            await registration.showNotification("Public Health Careers India", {
              body: message, icon: new URL("icon-192.png", ROOT).href, tag: "phci-new-jobs"
            });
          } catch {}
        }
      } else if (!Array.isArray(previous)) {
        note("Job alerts enabled. New verified jobs are checked while the home page is open. Background push is not enabled.");
      }
    } catch {
      // Network failures do not reset the baseline or produce false alerts.
    } finally { running = false; }
  }
  if (alerts) {
    updateAlerts();
    alerts.addEventListener("click", async () => {
      if (enabled()) {
        write(ALERT_KEY, "off");
        write(SEEN_KEY, "null");
        updateAlerts();
        note("Job alerts turned off.");
        return;
      }
      if (!write(ALERT_KEY, "on")) {
        note("Job alerts require browser storage. Enable storage and try again.");
        return;
      }
      updateAlerts();
      note("Job alerts enabled for this device while the home page is open.");
      if ("Notification" in window && Notification.permission === "default") {
        try { await Notification.requestPermission(); } catch {}
      }
      await checkJobs();
    });
    const check = () => { if (!document.hidden) checkJobs(); };
    window.addEventListener("focus", check);
    window.addEventListener("online", check);
    document.addEventListener("visibilitychange", check);
    window.addEventListener("storage", event => { if (event.key === ALERT_KEY) updateAlerts(); });
    setInterval(check, 5 * 60 * 1000);
    check();
  }
})();
