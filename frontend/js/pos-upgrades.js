/* =============================================================================
   MODUL UPGRADE OPERASIONAL UMKM (frontend/js/pos-upgrades.js)
   1. Cetak Struk Thermal 58mm & 80mm (Format printer struk kasir UMKM)
   2. Konversi Multi-Satuan Pembelian (Karton/Dus -> Pcs, Lusin -> Pcs, Kg -> Gram)
   3. Ekspor Workbook Excel Multi-Sheet (.xls SpreadsheetML native Excel)
   4. Kalkulasi Penjualan 14 Hari Riil dari Riwayat Penjualan (mengganti dummy [5,...])
   ============================================================================= */
(function (global) {
  let lastOpenedFakturId = null;

  function setLastOpenedFakturId(fakturId) {
    lastOpenedFakturId = fakturId;
  }

  // ── 1. Cetak Struk Thermal 58mm / 80mm ─────────────────────────────────────
  function cetakStrukThermal(fakturId = null, lebarMm = 58) {
    const targetId = fakturId || lastOpenedFakturId;
    const riwayat = typeof getRiwayatPenjualanData === "function" ? getRiwayatPenjualanData() : [];
    const record = targetId ? riwayat.find((r) => r.id === targetId) : riwayat[0];

    if (!record) {
      alert("Belum ada transaksi faktur yang dipilih untuk dicetak.");
      return;
    }

    const namaToko = localStorage.getItem("freshlog_store_name") || "TOKO FRESHLOG UMKM";
    const alamatToko = localStorage.getItem("freshlog_store_address") || "Sistem Inventaris FEFO Cerdas";
    const d = new Date(record.waktu);
    const tglFmt = isNaN(d.getTime())
      ? record.waktu
      : `${d.toLocaleDateString("id-ID")} ${d.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })}`;

    const itemsRows = (record.items || [])
      .map((item) => {
        const batchNote = (item.alokasiFEFO || []).length
          ? `<div class="batch-note">FEFO: ${item.alokasiFEFO.map((b) => `${b.code}(${b.qtyAlokasi})`).join(", ")}</div>`
          : "";
        return `
          <div class="item-row">
            <div class="item-name">${item.nama}</div>
            <div class="item-calc">
              <span>${item.qty} x ${Number(item.harga || 0).toLocaleString("id-ID")}</span>
              <span>${Number(item.subtotal || 0).toLocaleString("id-ID")}</span>
            </div>
            ${batchNote}
          </div>
        `;
      })
      .join("");

    const widthPx = lebarMm >= 80 ? "76mm" : "54mm";
    const fontSize = lebarMm >= 80 ? "12px" : "10.5px";
    const win = window.open("", "_blank", "width=380,height=640");
    if (!win) {
      alert("Popup diblokir browser. Izinkan popup untuk mencetak struk thermal.");
      return;
    }

    win.document.write(`<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <title>Struk Thermal ${lebarMm}mm - ${record.id}</title>
  <style>
    @page { size: ${lebarMm}mm auto; margin: 2mm; }
    * { box-sizing: border-box; }
    body {
      font-family: 'Courier New', Courier, monospace;
      width: ${widthPx};
      margin: 0 auto;
      padding: 4mm 2mm;
      color: #000;
      font-size: ${fontSize};
      line-height: 1.35;
    }
    .center { text-align: center; }
    .bold { font-weight: 700; }
    .line { border-top: 1px dashed #000; margin: 6px 0; }
    .meta-row, .total-row, .item-calc {
      display: flex;
      justify-content: space-between;
      gap: 6px;
    }
    .item-row { margin-bottom: 5px; }
    .item-name { font-weight: 700; }
    .batch-note { font-size: 0.85em; color: #333; }
    .grand-total { font-size: 1.15em; font-weight: 700; }
    .no-print { margin-top: 14px; text-align: center; }
    .no-print button {
      padding: 6px 12px; font-family: sans-serif; cursor: pointer;
      background: #137A4B; color: #fff; border: none; border-radius: 6px;
    }
    @media print { .no-print { display: none; } }
  </style>
</head>
<body>
  <div class="center bold" style="font-size: 1.15em;">${namaToko}</div>
  <div class="center">${alamatToko}</div>
  <div class="line"></div>
  <div class="meta-row"><span>No:</span><span>${record.id}</span></div>
  <div class="meta-row"><span>Tgl:</span><span>${tglFmt}</span></div>
  <div class="meta-row"><span>Kasir:</span><span>${record.petugas || "Admin"}</span></div>
  <div class="meta-row"><span>Plg:</span><span>${record.pelanggan || "Umum"}</span></div>
  <div class="line"></div>
  ${itemsRows}
  <div class="line"></div>
  <div class="total-row grand-total"><span>TOTAL</span><span>Rp ${Number(record.total || 0).toLocaleString("id-ID")}</span></div>
  <div class="total-row"><span>TUNAI</span><span>Rp ${Number(record.uangDiterima || record.total || 0).toLocaleString("id-ID")}</span></div>
  <div class="total-row"><span>KEMBALI</span><span>Rp ${Number(record.kembalian || 0).toLocaleString("id-ID")}</span></div>
  <div class="line"></div>
  <div class="center">Terima kasih telah berbelanja!</div>
  <div class="center" style="font-size: 0.85em;">Dikelola dengan FreshLog FEFO</div>
  <div class="no-print">
    <button onclick="window.print()">🖨️ Cetak Thermal (${lebarMm}mm)</button>
  </div>
  <script>window.onload = function() { setTimeout(function(){ window.print(); }, 250); };</script>
</body>
</html>`);
    win.document.close();
  }

  // ── 2. Konversi Multi-Satuan Pembelian (Dus/Karton/Lusin/Kg -> Pcs/Gram) ───
  const PRESET_KONVERSI = {
    pcs: 1,
    pack: 6,
    lusin: 12,
    karton: 24,
    kg_gram: 1000
  };

  function ubahPresetSatuanBeli() {
    const sel = document.getElementById("input-satuan-beli-pembelian");
    const isiEl = document.getElementById("input-konversi-isi-pembelian");
    if (!sel || !isiEl) return;
    const presetVal = PRESET_KONVERSI[sel.value] || 1;
    isiEl.value = presetVal;
    hitungKonversiSatuanBeli();
  }

  function getHasilKonversiPembelian() {
    const qtyRaw = parseFloat(document.getElementById("input-qty-pembelian")?.value) || 0;
    const hargaRaw = parseFloat(document.getElementById("input-harga-beli-pembelian")?.value) || 0;
    const satuanEl = document.getElementById("input-satuan-beli-pembelian");
    const isiEl = document.getElementById("input-konversi-isi-pembelian");

    const satuanKey = satuanEl ? satuanEl.value : "pcs";
    const isiPerSatuan = Math.max(1, parseFloat(isiEl?.value) || 1);
    const totalUnitDasar = Math.round(qtyRaw * isiPerSatuan);
    const hargaPerUnitDasar = isiPerSatuan > 1 ? Math.round(hargaRaw / isiPerSatuan) : hargaRaw;
    const satuanDasarLabel = satuanKey === "kg_gram" ? "Gram" : "Pcs";

    return {
      qtyBeli: qtyRaw,
      satuanKey,
      isiPerSatuan,
      totalUnitDasar,
      hargaBeliPerKemasan: hargaRaw,
      hargaPerUnitDasar,
      satuanDasarLabel,
      subtotal: Math.round(qtyRaw * hargaRaw)
    };
  }

  function hitungKonversiSatuanBeli() {
    const infoEl = document.getElementById("info-konversi-satuan-beli");
    const previewSubEl = document.getElementById("preview-subtotal-beli");
    const hasil = getHasilKonversiPembelian();

    if (infoEl) {
      if (hasil.isiPerSatuan > 1) {
        infoEl.style.display = "block";
        infoEl.innerHTML = `📦 Konversi otomatis: <strong>${hasil.qtyBeli}</strong> kemasan × <strong>${hasil.isiPerSatuan}</strong> = <strong>${hasil.totalUnitDasar} ${hasil.satuanDasarLabel}</strong> masuk stok (≈ Rp ${hasil.hargaPerUnitDasar.toLocaleString("id-ID")}/${hasil.satuanDasarLabel})`;
      } else {
        infoEl.style.display = "none";
      }
    }
    if (previewSubEl) {
      previewSubEl.innerText = `Rp ${hasil.subtotal.toLocaleString("id-ID")}`;
    }
    return hasil;
  }

  // ── 3. Ekspor Workbook Excel Multi-Sheet (.xls SpreadsheetML) ──────────────
  function _escapeXml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function _buildExcelSheet(name, headers, rows) {
    const headerCells = headers
      .map((h) => `<Cell ss:StyleID="sHeader"><Data ss:Type="String">${_escapeXml(h)}</Data></Cell>`)
      .join("");
    const bodyRows = rows
      .map((row) => {
        const cells = row
          .map((cell) => {
            const isNum = typeof cell === "number" && Number.isFinite(cell);
            return `<Cell><Data ss:Type="${isNum ? "Number" : "String"}">${_escapeXml(cell)}</Data></Cell>`;
          })
          .join("");
        return `<Row>${cells}</Row>`;
      })
      .join("");

    return `
      <Worksheet ss:Name="${_escapeXml(name.slice(0, 31))}">
        <Table>
          <Row>${headerCells}</Row>
          ${bodyRows}
        </Table>
      </Worksheet>
    `;
  }

  function unduhLaporanWorkbookExcel() {
    const allRecords = typeof getDataSourceLaporan === "function" ? getDataSourceLaporan() : [];
    const dampakList = typeof getDampakPanganList === "function" ? getDampakPanganList() : [];

    let totalOmzet = 0, totalBeli = 0, totalLaba = 0, qtyJual = 0, qtyBeli = 0;
    allRecords.forEach((r) => {
      if (r.jenis === "penjualan") {
        qtyJual += Number(r.qty || 0);
        totalOmzet += Number(r.total_nilai || 0);
        totalLaba += Number(r.laba || 0);
      } else {
        qtyBeli += Number(r.qty || 0);
        totalBeli += Number(r.total_nilai || 0);
      }
    });

    const sheetRingkasan = _buildExcelSheet(
      "Ringkasan KPI",
      ["Indikator", "Nilai"],
      [
        ["Tanggal Ekspor", new Date().toLocaleString("id-ID")],
        ["Total Item Terjual (Unit)", qtyJual],
        ["Total Omzet Penjualan (Rp)", totalOmzet],
        ["Total Stok Masuk (Unit)", qtyBeli],
        ["Total Belanja Pembelian (Rp)", totalBeli],
        ["Estimasi Margin Laba (Rp)", totalLaba],
        ["Total Catatan Dampak Pangan", dampakList.length]
      ]
    );

    const sheetTransaksi = _buildExcelSheet(
      "Detail Transaksi",
      ["Tanggal", "Aktivitas", "Produk", "Kategori", "Qty", "Harga Satuan (Rp)", "Total Nilai (Rp)", "Laba (Rp)", "Keterangan"],
      allRecords.map((r) => [
        r.tanggal || "",
        r.jenis === "penjualan" ? "Penjualan" : "Pembelian",
        r.produk || "",
        r.kategori || "",
        Number(r.qty || 0),
        Number(r.harga_satuan || 0),
        Number(r.total_nilai || 0),
        Number(r.laba || 0),
        r.keterangan || ""
      ])
    );

    const sheetDampak = _buildExcelSheet(
      "Dampak Pangan FEFO",
      ["Tanggal", "Batch ID", "Produk", "Aksi", "Tipe Dampak", "Qty (Unit/Kg)", "Nilai Rupiah (Rp)", "Petugas"],
      dampakList.map((d) => [
        d.tanggal || "",
        d.batch_id || "",
        d.produk || "",
        d.aksi || "",
        d.tipe || "",
        Number(d.qty_kg || 0),
        Number(d.nilai_rupiah || 0),
        d.user_id || ""
      ])
    );

    const workbookXml = `<?xml version="1.0" encoding="UTF-8"?>
<?mso-application progid="Excel.Sheet"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
  xmlns:o="urn:schemas-microsoft-com:office:office"
  xmlns:x="urn:schemas-microsoft-com:office:excel"
  xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
  <Styles>
    <Style ss:ID="sHeader">
      <Font ss:Bold="1" ss:Color="#FFFFFF"/>
      <Interior ss:Color="#137A4B" ss:Pattern="Solid"/>
    </Style>
  </Styles>
  ${sheetRingkasan}
  ${sheetTransaksi}
  ${sheetDampak}
</Workbook>`;

    const blob = new Blob([workbookXml], { type: "application/vnd.ms-excel;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `FreshLog_Laporan_Lengkap_${new Date().toISOString().slice(0, 10)}.xls`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ── 4. Kalkulasi Penjualan 14 Hari Riil per Produk ─────────────────────────
  function hitungPenjualan14HariProduk(namaProduk) {
    const hasil = new Array(14).fill(0);
    if (!namaProduk) return hasil;

    const riwayat = typeof getRiwayatPenjualanData === "function" ? getRiwayatPenjualanData() : [];
    const targetLower = String(namaProduk).trim().toLowerCase();
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    riwayat.forEach((trx) => {
      const dt = new Date(trx.waktu);
      if (isNaN(dt.getTime())) return;
      dt.setHours(0, 0, 0, 0);
      const diffDays = Math.floor((today - dt) / 86400000);
      if (diffDays < 0 || diffDays >= 14) return;
      const idx = 13 - diffDays;
      (trx.items || []).forEach((it) => {
        if (String(it.nama || "").trim().toLowerCase() === targetLower) {
          hasil[idx] += Number(it.qty || 0);
        }
      });
    });

    // Jika produk benar-benar baru dan belum pernah terjual dalam 14 hari, kembalikan array 0 (jujur, tanpa dummy)
    return hasil;
  }

  global.setLastOpenedFakturId = setLastOpenedFakturId;
  global.cetakStrukThermal = cetakStrukThermal;
  global.ubahPresetSatuanBeli = ubahPresetSatuanBeli;
  global.getHasilKonversiPembelian = getHasilKonversiPembelian;
  global.hitungKonversiSatuanBeli = hitungKonversiSatuanBeli;
  global.unduhLaporanWorkbookExcel = unduhLaporanWorkbookExcel;
  global.hitungPenjualan14HariProduk = hitungPenjualan14HariProduk;
})(window);
