/* =============================================================================
   MODUL PWA INSTALL & SERVICE WORKER (frontend/js/pwa-init.js)
   Mendaftarkan Service Worker untuk akses offline & tombol Install Aplikasi.
   ============================================================================= */
(function (global) {
  let deferredPrompt = null;

  if ("serviceWorker" in navigator && (window.location.protocol === "https:" || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1")) {
    window.addEventListener("load", () => {
      navigator.serviceWorker
        .register("/sw.js")
        .then((reg) => {
          console.log("[FreshLog PWA] Service Worker aktif:", reg.scope);
        })
        .catch((err) => {
          console.warn("[FreshLog PWA] Registrasi Service Worker dilewati:", err);
        });
    });
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    const btnInstall = document.getElementById("btn-install-pwa");
    if (btnInstall) {
      btnInstall.style.display = "inline-flex";
    }
  });

  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    const btnInstall = document.getElementById("btn-install-pwa");
    if (btnInstall) btnInstall.style.display = "none";
    if (typeof tampilkanToast === "function") {
      tampilkanToast("FreshLog berhasil di-install sebagai aplikasi!");
    }
  });

  async function installAplikasiFreshLog() {
    if (!deferredPrompt) {
      alert("Untuk meng-install FreshLog, klik ikon 'Install' di address bar browser atau pilih 'Tambahkan ke Layar Utama' di menu HP.");
      return;
    }
    deferredPrompt.prompt();
    await deferredPrompt.userChoice;
    deferredPrompt = null;
    const btnInstall = document.getElementById("btn-install-pwa");
    if (btnInstall) btnInstall.style.display = "none";
  }

  global.installAplikasiFreshLog = installAplikasiFreshLog;
})(window);
