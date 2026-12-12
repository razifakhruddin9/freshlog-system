/* =============================================================================
   MODUL JADWAL OTOMATIS NOTIFIKASI TELEGRAM (frontend/js/telegram-scheduler-ui.js)
   Mengelola penjadwalan harian alert FEFO H-7/H-3/H-0 (WIB) via FastAPI Scheduler.
   ============================================================================= */
(function (global) {
  function _getApiBase() {
    return typeof FRESHLOG_API_BASE !== "undefined" ? FRESHLOG_API_BASE : "";
  }

  async function muatJadwalNotifikasiBot() {
    const statusEl = document.getElementById("bot-scheduler-status");
    const chkEnabled = document.getElementById("bot-auto-enabled");
    const inputHour = document.getElementById("bot-auto-hour-wib");
    const inputChat = document.getElementById("inputChatId");

    try {
      const fetcher = typeof freshlogApiFetch === "function" ? freshlogApiFetch : fetch;
      const res = await fetcher(`${_getApiBase()}/notifikasi/jadwal`, { method: "GET" });
      if (!res.ok) return;
      const json = await res.json();
      const jadwal = json.jadwal || {};
      if (chkEnabled) chkEnabled.checked = Boolean(jadwal.enabled);
      if (inputHour && typeof jadwal.hour_wib === "number") inputHour.value = String(jadwal.hour_wib);
      if (inputChat && !inputChat.value && jadwal.chat_id) inputChat.value = jadwal.chat_id;
      if (statusEl) {
        const lastSent = jadwal.last_sent_date ? ` • Terakhir terkirim: ${jadwal.last_sent_date}` : "";
        statusEl.innerHTML = jadwal.enabled
          ? `✅ Penjadwal otomatis aktif setiap hari pukul <strong>${String(jadwal.hour_wib ?? 7).padStart(2, "0")}:00 WIB</strong>${lastSent}`
          : "⏸️ Penjadwal otomatis sedang nonaktif.";
      }
    } catch (e) {
      if (statusEl) {
        statusEl.textContent = "ℹ️ Server backend sedang offline. Konfigurasi jadwal akan tersinkron saat online.";
      }
    }
  }

  async function simpanJadwalNotifikasiOtomatis() {
    const chatId = (document.getElementById("inputChatId")?.value || "").trim();
    const enabled = Boolean(document.getElementById("bot-auto-enabled")?.checked);
    const hourWib = parseInt(document.getElementById("bot-auto-hour-wib")?.value || "7", 10);

    try {
      const fetcher = typeof freshlogApiFetch === "function" ? freshlogApiFetch : fetch;
      const res = await fetcher(`${_getApiBase()}/notifikasi/jadwal`, {
        method: "POST",
        body: JSON.stringify({
          enabled,
          chat_id: chatId,
          hour_wib: Number.isNaN(hourWib) ? 7 : hourWib
        })
      });
      const json = await res.json();
      if (res.ok) {
        if (typeof tampilkanToast === "function") tampilkanToast(json.message || "Jadwal otomatis disimpan!");
        else alert(json.message || "Jadwal otomatis disimpan!");
        muatJadwalNotifikasiBot();
      } else {
        alert("Gagal menyimpan jadwal: " + (json.detail || "Periksa hak akses Admin Anda."));
      }
    } catch (err) {
      alert("Gagal menghubungi server untuk menyimpan jadwal otomatis: " + err.message);
    }
  }

  async function kirimRingkasanFefoSekarang() {
    const chatId = (document.getElementById("inputChatId")?.value || "").trim();
    const previewEl = document.getElementById("bot-digest-preview");
    const batches = typeof dataBatchDemo !== "undefined" && Array.isArray(dataBatchDemo)
      ? dataBatchDemo.map((b) => ({
          batch_id: b.code,
          produk: b.name,
          sisa_stok: Number(b.stock) || 0,
          tanggal_kedaluwarsa: b.expiry_date
        }))
      : [];

    try {
      const fetcher = typeof freshlogApiFetch === "function" ? freshlogApiFetch : fetch;
      const res = await fetcher(`${_getApiBase()}/notifikasi/kirim-ringkasan-harian`, {
        method: "POST",
        body: JSON.stringify({ chat_id: chatId || null, batches })
      });
      const json = await res.json();
      if (previewEl && json.ringkasan) {
        previewEl.style.display = "block";
        previewEl.innerHTML = `
          <div style="font-weight:700; margin-bottom:6px; color:#137A4B;">
            ${json.status === "success" ? "✅ Ringkasan Terkirim ke Telegram" : "📋 Pratinjau Ringkasan FEFO Harian"}
          </div>
          <div style="white-space:pre-wrap; font-size:0.84rem; line-height:1.5; color:#1e293b;">${json.ringkasan.pesan_html}</div>
          ${json.status !== "success" ? `<div style="margin-top:8px; font-size:0.78rem; color:#b45309;">ℹ️ ${json.message || ""}</div>` : ""}
        `;
      }
      if (json.status === "success" && typeof tampilkanToast === "function") {
        tampilkanToast("Ringkasan alert FEFO harian terkirim ke Telegram!");
      }
    } catch (err) {
      alert("Gagal memicu ringkasan FEFO: " + err.message);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(muatJadwalNotifikasiBot, 1500);
  });

  global.muatJadwalNotifikasiBot = muatJadwalNotifikasiBot;
  global.simpanJadwalNotifikasiOtomatis = simpanJadwalNotifikasiOtomatis;
  global.kirimRingkasanFefoSekarang = kirimRingkasanFefoSekarang;
})(window);
