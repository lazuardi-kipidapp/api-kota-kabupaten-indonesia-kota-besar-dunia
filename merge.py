import pandas as pd
import glob
import os
import re
import hashlib

# === Helper: ubah teks ke format aman ===
def slugify(text):
    return re.sub(r'[^A-Za-z0-9]', '', str(text)).upper()

# === Helper: ambil kode negara (3 huruf) ===
def country_code(name):
    return slugify(name)[:3] if isinstance(name, str) else 'UNK'

# === Helper: buat hash provinsi + kota ===
def prov_city_hash(province, city):
    combo = f"{province}_{city}"
    return hashlib.md5(combo.encode('utf-8')).hexdigest()[:6].upper()  # 6 karakter

# === Helper: buat ID akhir tanpa underscore ===
def make_id(row):
    ctry = country_code(row['country_en'])
    hash_pc = prov_city_hash(row['province_en'], row['city_en'])
    return f"{ctry}{hash_pc}"  # tanpa underscore

# === 1. File dunia ===
world = pd.read_csv('world.csv')
world = world[world['country_en'].str.lower() != 'indonesia']

# === 2. File kota Indonesia ===
indo_city = pd.read_csv('kota.csv')
indo_city = indo_city.rename(columns={
    'Kota/Kabupaten': 'city_en',
    'Provinsi': 'province_en',
    'Latitude': 'latitude',
    'Longitude': 'longitude'
})
indo_city['country_en'] = 'Indonesia'
indo_city = indo_city[['city_en', 'province_en', 'country_en', 'latitude', 'longitude']]

# === 3. Folder kabupaten ===
kabupaten_files = glob.glob(os.path.join('kabupaten', '*.csv'))
kabupaten_list = []

for file in kabupaten_files:
    try:
        df = pd.read_csv(file)
        if 'Kabupaten' in df.columns:
            df = df.rename(columns={
                'Kabupaten': 'city_en',
                'Provinsi': 'province_en',
                'Latitude': 'latitude',
                'Longitude': 'longitude'
            })
            df['country_en'] = 'Indonesia'
            df = df[['city_en', 'province_en', 'country_en', 'latitude', 'longitude']]
            kabupaten_list.append(df)
            print(f"✅ {os.path.basename(file)} dimuat")
    except Exception as e:
        print(f"⚠️ Gagal baca {os.path.basename(file)}: {e}")

indo_kabupaten = pd.concat(kabupaten_list, ignore_index=True) if kabupaten_list else pd.DataFrame()

# === 4. Gabungkan semua ===
merged = pd.concat([world, indo_city, indo_kabupaten], ignore_index=True).drop_duplicates()

# === 5. Tambahkan kolom ID unik tanpa underscore ===
merged['id'] = merged.apply(make_id, axis=1)

# === 6. Simpan hasil akhir ===
merged.to_csv('merged_data.csv', index=False, encoding='utf-8')
print("🎉 Selesai! File merged_data.csv sudah dibuat dengan ID unik tanpa underscore.")
