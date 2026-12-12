/* =============================================================================
   MODUL UPGRADE OCR VISION (frontend/js/ocr-upgrade.js)
   - Kompresi & resize gambar nota di sisi browser via Canvas sebelum upload
   - Indikator transparan antara Gemini Vision AI Live vs Mode Fallback
   ============================================================================= */
(function (global) {
  /**
   * Mengompres foto nota agar ukuran upload cepat (< 400KB) tanpa merusak keterbacaan teks.
   */
  async function kompresGambarNota(file, maxDimension = 1400, quality = 0.82) {
    if (!file || !file.type || !file.type.startsWith("image/")) {
      return file;
    }
    // Jika file sudah sangat kecil (< 220 KB), tidak perlu dikompres ulang
    if (file.size <= 220 * 1024) {
      return file;
    }

    try {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => resolve(e.target.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });

      const img = await new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = reject;
        image.src = dataUrl;
      });

      let width = img.naturalWidth || img.width;
      let height = img.naturalHeight || img.height;
      if (width > maxDimension || height > maxDimension) {
        if (width >= height) {
          height = Math.round((height * maxDimension) / width);
          width = maxDimension;
        } else {
          width = Math.round((width * maxDimension) / height);
          height = maxDimension;
        }
      }

      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return file;

      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, width, height);
      ctx.drawImage(img, 0, 0, width, height);

      const blob = await new Promise((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", quality)
      );
      if (!blob || blob.size >= file.size) {
        return file;
      }

      const baseName = (file.name || "nota.jpg").replace(/\.[^.]+$/, "");
      return new File([blob], `${baseName}_compressed.jpg`, {
        type: "image/jpeg",
        lastModified: Date.now()
      });
    } catch (err) {
      console.warn("[OCR Upgrade] Kompresi dilewati, memakai file asli:", err);
      return file;
    }
  }

  function renderBannerModeOCR(meta) {
    const mode = (meta && meta.mode) || "gemini_vision_live";
    const model = (meta && meta.model_used) || "Gemini Vision";
    const warning = (meta && meta.warning) || "";
    const compressedInfo = (meta && meta.compressedInfo) || "";

    if (mode === "fallback_vision") {
      return `
        <div style="background:#FFFBEB; border:1px solid #FDE68A; color:#92400E; padding:9px 12px; border-radius:8px; margin-bottom:10px; font-size:0.82rem; line-height:1.45;">
          <strong>⚠️ Mode Fallback Aktif</strong> — ${warning || "AI Vision sedang tidak terjangkau, menampilkan contoh hasil ekstraksi. Silakan tinjau atau sesuaikan item sebelum disimpan."}
        </div>
      `;
    }
    return `
      <div style="background:#ECFDF5; border:1px solid #A7F3D0; color:#065F46; padding:7px 12px; border-radius:8px; margin-bottom:10px; font-size:0.8rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
        <span><strong>✨ Gemini Vision Live</strong> (${model})</span>
        ${compressedInfo ? `<span style="color:#047857;">${compressedInfo}</span>` : ""}
      </div>
    `;
  }

  global.kompresGambarNota = kompresGambarNota;
  global.renderBannerModeOCR = renderBannerModeOCR;
})(window);
