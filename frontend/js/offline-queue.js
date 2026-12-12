/* =============================================================================
   MODUL ANTREAN OFFLINE-FIRST (frontend/js/offline-queue.js)
   Menyimpan transaksi kasir, pemotongan batch, & dampak pangan saat internet mati,
   lalu otomatis menyinkronkannya ke Backend FastAPI & Supabase begitu online.
   ============================================================================= */
(function (global) {
  const QUEUE_KEY = "freshlog_offline_sync_queue_v1";
  let isFlushing = false;

  function loadOfflineQueue() {
    try {
      const raw = localStorage.getItem(QUEUE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) {
      return [];
    }
  }

  function saveOfflineQueue(items) {
    try {
      localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
    } catch (e) {}
    updateNetworkPillUI();
  }

  function enqueueOfflineTask(type, payload) {
    const queue = loadOfflineQueue();
    queue.push({
      id: `Q-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      type,
      payload,
      createdAt: new Date().toISOString()
    });
    saveOfflineQueue(queue);
    return queue.length;
  }

  async function executeQueuedTask(task) {
    const apiBase = typeof FRESHLOG_API_BASE !== "undefined" ? FRESHLOG_API_BASE : "";
    const headers = typeof getAuthHeaders === "function"
      ? getAuthHeaders({ "Content-Type": "application/json" })
      : { "Content-Type": "application/json" };

    switch (task.type) {
      case "dampak_aksi_akhir": {
        const res = await fetch(`${apiBase}/dampak-pangan/catat-aksi-akhir`, {
          method: "POST",
          headers,
          body: JSON.stringify(task.payload)
        });
        // 400 idempotent berarti sudah pernah tercatat sebelumnya -> anggap selesai
        return res.ok || res.status === 400;
      }
      case "dampak_penjualan": {
        const res = await fetch(`${apiBase}/dampak-pangan/penjualan-normal`, {
          method: "POST",
          headers,
          body: JSON.stringify(task.payload)
        });
        return res.ok;
      }
      case "supabase_batch":
        if (typeof syncBatchKeSupabase === "function") {
          await syncBatchKeSupabase(task.payload, true);
          return true;
        }
        return false;
      case "supabase_sale":
        if (typeof syncPenjualanKeSupabase === "function") {
          await syncPenjualanKeSupabase(task.payload, true);
          return true;
        }
        return false;
      case "supabase_dampak":
        if (typeof syncDampakPanganKeSupabase === "function") {
          await syncDampakPanganKeSupabase(task.payload, true);
          return true;
        }
        return false;
      default:
        return true;
    }
  }

  async function flushOfflineQueue(showToast = false) {
    if (isFlushing || !navigator.onLine) {
      updateNetworkPillUI();
      return { synced: 0, remaining: loadOfflineQueue().length };
    }
    const queue = loadOfflineQueue();
    if (queue.length === 0) {
      updateNetworkPillUI();
      return { synced: 0, remaining: 0 };
    }

    isFlushing = true;
    updateNetworkPillUI();
    const remaining = [];
    let synced = 0;

    for (const task of queue) {
      try {
        const ok = await executeQueuedTask(task);
        if (ok) synced++;
        else remaining.push(task);
      } catch (err) {
        remaining.push(task);
      }
    }

    isFlushing = false;
    saveOfflineQueue(remaining);

    if (showToast && synced > 0 && typeof tampilkanToast === "function") {
      tampilkanToast(`Sinkronisasi offline selesai: ${synced} antrean terkirim ke cloud.`);
    }
    return { synced, remaining: remaining.length };
  }

  function updateNetworkPillUI() {
    const pill = document.getElementById("pwa-network-pill");
    const dot = document.getElementById("pwa-network-dot");
    const text = document.getElementById("pwa-network-text");
    if (!pill || !dot || !text) return;

    const count = loadOfflineQueue().length;
    if (!navigator.onLine) {
      pill.style.background = "#FEF2F2";
      pill.style.color = "#991B1B";
      pill.style.borderColor = "#FECACA";
      dot.style.background = "#EF4444";
      text.textContent = count > 0 ? `Offline (${count} antrean)` : "Mode Offline";
    } else if (isFlushing) {
      pill.style.background = "#EFF6FF";
      pill.style.color = "#1D4ED8";
      pill.style.borderColor = "#BFDBFE";
      dot.style.background = "#3B82F6";
      text.textContent = "Menyinkronkan...";
    } else if (count > 0) {
      pill.style.background = "#FFFBEB";
      pill.style.color = "#92400E";
      pill.style.borderColor = "#FDE68A";
      dot.style.background = "#F59E0B";
      text.textContent = `Antrean Sync (${count})`;
    } else {
      pill.style.background = "#ECFDF5";
      pill.style.color = "#065F46";
      pill.style.borderColor = "#A7F3D0";
      dot.style.background = "#10B981";
      text.textContent = "Online • Tersinkron";
    }
  }

  window.addEventListener("online", () => {
    updateNetworkPillUI();
    flushOfflineQueue(true);
  });
  window.addEventListener("offline", updateNetworkPillUI);
  document.addEventListener("DOMContentLoaded", () => {
    updateNetworkPillUI();
    if (navigator.onLine) {
      setTimeout(() => flushOfflineQueue(false), 1800);
    }
  });

  global.loadOfflineQueue = loadOfflineQueue;
  global.enqueueOfflineTask = enqueueOfflineTask;
  global.flushOfflineQueue = flushOfflineQueue;
  global.updateNetworkPillUI = updateNetworkPillUI;
})(window);
