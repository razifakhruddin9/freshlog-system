-- ==============================================================================
-- SKRIP SKEMA DATABASE SUPABASE (POSTGRESQL) - FRESHLOG v2.0 (FEFO & DAMPAK PANGAN)
-- ==============================================================================
-- Petunjuk:
-- 1. Buka dashboard Supabase Anda (https://supabase.com/dashboard)
-- 2. Pilih Project Anda -> Masuk ke menu "SQL Editor"
-- 3. Klik "New Query", paste skrip ini seluruhnya, lalu klik tombol "Run".
-- ==============================================================================

-- 1. TABEL BATCH INVENTARIS (STOK FISIK, EXPIRED DATE, & STATUS FINAL)
CREATE TABLE IF NOT EXISTS public.batch (
    batch_id TEXT PRIMARY KEY,
    produk TEXT NOT NULL,
    sisa_stok NUMERIC NOT NULL DEFAULT 0,
    tanggal_kedaluwarsa DATE NOT NULL,
    kategori TEXT DEFAULT 'Makanan Fresh',
    status TEXT NOT NULL DEFAULT 'AKTIF',
    is_final BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Migrasi aman jika tabel sudah pernah dibuat sebelumnya
ALTER TABLE public.batch ADD COLUMN IF NOT EXISTS kategori TEXT DEFAULT 'Makanan Fresh';
ALTER TABLE public.batch ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'AKTIF';
ALTER TABLE public.batch ADD COLUMN IF NOT EXISTS is_final BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.batch ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();
ALTER TABLE public.batch ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

CREATE INDEX IF NOT EXISTS idx_batch_produk ON public.batch (produk);
CREATE INDEX IF NOT EXISTS idx_batch_exp ON public.batch (tanggal_kedaluwarsa);
CREATE INDEX IF NOT EXISTS idx_batch_status ON public.batch (status);

-- 2. TABEL MASTER PRODUK (TERMASUK KONVERSI MULTI-SATUAN BELI -> JUAL)
CREATE TABLE IF NOT EXISTS public.products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT DEFAULT 'Makanan Fresh',
    buy_price NUMERIC DEFAULT 0,
    price NUMERIC DEFAULT 0,
    satuan_beli TEXT DEFAULT 'Pcs',
    satuan_jual TEXT DEFAULT 'Pcs',
    konversi_satuan NUMERIC DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.products ADD COLUMN IF NOT EXISTS satuan_beli TEXT DEFAULT 'Pcs';
ALTER TABLE public.products ADD COLUMN IF NOT EXISTS satuan_jual TEXT DEFAULT 'Pcs';
ALTER TABLE public.products ADD COLUMN IF NOT EXISTS konversi_satuan NUMERIC DEFAULT 1;

CREATE INDEX IF NOT EXISTS idx_products_name ON public.products (name);

-- 3. TABEL RIWAYAT TRANSAKSI PEMBELIAN (BARANG MASUK)
CREATE TABLE IF NOT EXISTS public.purchases (
    id TEXT PRIMARY KEY,
    pemasok TEXT NOT NULL,
    waktu TIMESTAMPTZ DEFAULT NOW(),
    total_biaya NUMERIC DEFAULT 0,
    items JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_purchases_pemasok ON public.purchases (pemasok);
CREATE INDEX IF NOT EXISTS idx_purchases_waktu ON public.purchases (waktu);

-- 4. TABEL RIWAYAT TRANSAKSI PENJUALAN (KASIR / BARANG KELUAR)
CREATE TABLE IF NOT EXISTS public.sales (
    id TEXT PRIMARY KEY,
    waktu TIMESTAMPTZ DEFAULT NOW(),
    kasir TEXT DEFAULT 'Admin Toko',
    pelanggan TEXT DEFAULT 'Pelanggan Umum',
    total_pendapatan NUMERIC DEFAULT 0,
    items JSONB DEFAULT '[]'::jsonb,
    alokasi_batch JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sales_waktu ON public.sales (waktu);
CREATE INDEX IF NOT EXISTS idx_sales_kasir ON public.sales (kasir);

-- 5. TABEL DAMPAK PANGAN (SINGLE SOURCE OF TRUTH: TERSELAMATKAN vs TIDAK TERSELAMATKAN)
CREATE TABLE IF NOT EXISTS public.dampak_pangan (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    produk TEXT NOT NULL,
    qty_kg NUMERIC NOT NULL DEFAULT 0,
    nilai_rupiah BIGINT NOT NULL DEFAULT 0,
    tipe TEXT NOT NULL CHECK (tipe IN ('TERSELAMATKAN', 'TIDAK_TERSELAMATKAN')),
    aksi TEXT NOT NULL CHECK (aksi IN ('TERJUAL', 'DONASI', 'BUSUK')),
    tanggal DATE NOT NULL DEFAULT CURRENT_DATE,
    waktu TIMESTAMPTZ DEFAULT NOW(),
    user_id TEXT DEFAULT 'admin',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dampak_tanggal ON public.dampak_pangan (tanggal);
CREATE INDEX IF NOT EXISTS idx_dampak_batch ON public.dampak_pangan (batch_id);
CREATE INDEX IF NOT EXISTS idx_dampak_tipe ON public.dampak_pangan (tipe);

-- 6. TABEL PENGGUNA SISTEM (TANPA PASSWORD PLAINTEXT KE PUBLIK)
CREATE TABLE IF NOT EXISTS public.users (
    username TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'staff' CHECK (role IN ('admin', 'staff')),
    label_role TEXT DEFAULT 'Staf',
    shift TEXT DEFAULT '-',
    telepon TEXT DEFAULT '',
    email TEXT DEFAULT '',
    password_hash TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.users ADD COLUMN IF NOT EXISTS password_hash TEXT DEFAULT '';

-- ==============================================================================
-- KEAMANAN & ROW LEVEL SECURITY (RLS) HARDENING
-- ==============================================================================
ALTER TABLE public.batch ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.purchases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sales ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dampak_pangan ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

-- PENTING: Cabut policy terbuka pada tabel `users` agar publik (anon key)
-- TIDAK dapat membaca/menulis kredensial pengguna secara langsung!
-- Operasi autentikasi & manajemen akun harus melalui Backend FastAPI (service_role) atau Supabase Auth.
DROP POLICY IF EXISTS "Anon CRUD Users" ON public.users;
DROP POLICY IF EXISTS "Service Role Full Access Users" ON public.users;
CREATE POLICY "Service Role Full Access Users" ON public.users
    FOR ALL
    USING (auth.role() = 'service_role')
    WITH CHECK (auth.role() = 'service_role');

-- Policy Operasional Inventaris (Mode Demo / Sync Langsung Browser)
-- CATATAN PRODUKSI: Untuk produksi penuh dengan Supabase Auth, ganti `true`
-- menjadi `auth.role() IN ('authenticated', 'service_role')`.
DROP POLICY IF EXISTS "Anon CRUD Batch" ON public.batch;
CREATE POLICY "Anon CRUD Batch" ON public.batch
    FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Anon CRUD Products" ON public.products;
CREATE POLICY "Anon CRUD Products" ON public.products
    FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Anon CRUD Purchases" ON public.purchases;
CREATE POLICY "Anon CRUD Purchases" ON public.purchases
    FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Anon CRUD Sales" ON public.sales;
CREATE POLICY "Anon CRUD Sales" ON public.sales
    FOR ALL USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Anon CRUD Dampak Pangan" ON public.dampak_pangan;
CREATE POLICY "Anon CRUD Dampak Pangan" ON public.dampak_pangan
    FOR ALL USING (true) WITH CHECK (true);

-- ==============================================================================
-- TEMPLATE POLICY KETAT PRODUKSI (Uncomment setelah migrasi ke Supabase Auth)
-- ==============================================================================
-- DROP POLICY IF EXISTS "Anon CRUD Batch" ON public.batch;
-- CREATE POLICY "Auth Batch" ON public.batch FOR ALL USING (auth.role() IN ('authenticated', 'service_role')) WITH CHECK (auth.role() IN ('authenticated', 'service_role'));
-- DROP POLICY IF EXISTS "Anon CRUD Products" ON public.products;
-- CREATE POLICY "Auth Products" ON public.products FOR ALL USING (auth.role() IN ('authenticated', 'service_role')) WITH CHECK (auth.role() IN ('authenticated', 'service_role'));
-- DROP POLICY IF EXISTS "Anon CRUD Purchases" ON public.purchases;
-- CREATE POLICY "Auth Purchases" ON public.purchases FOR ALL USING (auth.role() IN ('authenticated', 'service_role')) WITH CHECK (auth.role() IN ('authenticated', 'service_role'));
-- DROP POLICY IF EXISTS "Anon CRUD Sales" ON public.sales;
-- CREATE POLICY "Auth Sales" ON public.sales FOR ALL USING (auth.role() IN ('authenticated', 'service_role')) WITH CHECK (auth.role() IN ('authenticated', 'service_role'));
-- DROP POLICY IF EXISTS "Anon CRUD Dampak Pangan" ON public.dampak_pangan;
-- CREATE POLICY "Auth Dampak" ON public.dampak_pangan FOR ALL USING (auth.role() IN ('authenticated', 'service_role')) WITH CHECK (auth.role() IN ('authenticated', 'service_role'));
