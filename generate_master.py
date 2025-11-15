import os
import re
import hashlib
import pandas as pd
from difflib import SequenceMatcher
from datetime import datetime

# ================== CONFIG ==================
MERGED_FILE = 'merged_data.csv'      # file gabungan kota dunia + Indo
ISO_FILE = 'iso_countries.csv'       # file referensi ISO
OUT_DIR = 'output'                   # folder output
SIMILARITY_THRESHOLD = 0.86          # batas kemiripan nama negara (0–1)
# ============================================

# ---------- Utility Functions ----------
def slugify(text):
    return re.sub(r'[^A-Za-z0-9]', '', str(text)).upper()

def normalize_name(name):
    """Hilangkan karakter aneh, ubah kapitalisasi rapi"""
    name = str(name).strip()
    name = name.encode('latin1', errors='ignore').decode('utf-8', errors='ignore')
    name = re.sub(r'[^A-Za-z0-9\s\'-]', '', name)
    return name.title().strip()

def similar(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

def hash_code(text, length=3):
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:length].upper()

def generate_city_code(c_code, prov_name, city_name, used_codes):
    """
    Generate human-friendly unique city code (10–12 chars)
    c_code: 3-letter country code
    prov_name: nama provinsi
    city_name: nama kota
    used_codes: dict untuk track collision
    """
    def slug(s, n=4):
        s = re.sub(r'[^A-Za-z0-9]', '', s).upper()
        return s[:n].ljust(n, 'X')  # pad dengan X jika kurang dari n karakter

    prov_part = slug(prov_name, 3)
    city_part = slug(city_name, 4)
    base_code = f"{c_code}{prov_part}{city_part}"  # total 10 karakter

    # tangani collision
    if base_code not in used_codes:
        used_codes[base_code] = 0
        return base_code
    else:
        used_codes[base_code] += 1
        suffix = f"{used_codes[base_code]:02d}"  # 01, 02, ...
        return f"{base_code}{suffix}"  # total max 12 karakter

# ---------- Load ISO Countries ----------
iso_map = {}
if os.path.exists(ISO_FILE):
    try:
        df_iso = pd.read_csv(ISO_FILE)
        name_col = next((c for c in df_iso.columns if 'english' in c.lower()), None)
        alpha3_col = next((c for c in df_iso.columns if 'alpha-3' in c.lower()), None)
        if name_col and alpha3_col:
            for _, row in df_iso.iterrows():
                name = normalize_name(row[name_col])
                code = str(row[alpha3_col]).strip().upper()
                if re.fullmatch(r'[A-Z]{3}', code):
                    iso_map[slugify(name)] = code
        print(f"✅ ISO country mapping loaded: {len(iso_map)} entries")
    except Exception as e:
        print("⚠️  Gagal baca ISO file:", e)
else:
    print("⚠️  iso_countries.csv tidak ditemukan — semua kode negara akan dibuat manual.")

# ---------- Load merged data ----------
if not os.path.exists(MERGED_FILE):
    raise FileNotFoundError(f"{MERGED_FILE} tidak ditemukan!")

df = pd.read_csv(MERGED_FILE)
df['country_en'] = df['country_en'].apply(normalize_name)
df['province_en'] = df['province_en'].apply(normalize_name)
df['city_en'] = df['city_en'].apply(normalize_name)

# ---------- Detect similar country names ----------
countries = sorted(df['country_en'].dropna().unique())
checked_pairs = set()
print("\n🔍 Cek kemiripan nama negara...\n")
for i, c1 in enumerate(countries):
    for j, c2 in enumerate(countries):
        if i >= j: continue
        if (c1, c2) in checked_pairs: continue
        sim = similar(c1, c2)
        if sim > SIMILARITY_THRESHOLD:
            print(f"⚠️  Mirip: {c1} ↔ {c2} (similarity={sim:.2f})")
            choice = input("Pilih yang benar (1/2/Enter skip): ")
            if choice == '1':
                df.loc[df['country_en'] == c2, 'country_en'] = c1
                print(f"✅  Ganti '{c2}' jadi '{c1}'")
            elif choice == '2':
                df.loc[df['country_en'] == c1, 'country_en'] = c2
                print(f"✅  Ganti '{c1}' jadi '{c2}'")
            else:
                print("⏭️ Lewat.")
            checked_pairs.add((c1, c2))

# ---------- Map country codes ----------
country_dict = {}
for name in sorted(df['country_en'].dropna().unique()):
    key = slugify(name)
    code = iso_map.get(key, slugify(name)[:3])
    country_dict[code] = name

# ---------- Generate timestamps ----------
now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ---------- Build countries dataframe ----------
countries_df = pd.DataFrame([
    {'id': i+1, 'code': code, 'name': name, 'created_at': now, 'updated_at': now}
    for i, (code, name) in enumerate(sorted(country_dict.items()))
])

# ---------- Build provinces & cities ----------
provinces_data = []
cities_data = []
prov_seen = {}
prov_id = 1
city_id = 1
city_used_codes = {}

for _, row in df.iterrows():
    c_name = row['country_en']
    p_name = row['province_en']
    city = row['city_en']

    c_code = next((k for k, v in country_dict.items() if v == c_name), None)
    if not c_code:
        continue

    country_row = countries_df.loc[countries_df['code'] == c_code]
    country_id = int(country_row['id'].values[0])

    # ---------- Province ----------
    p_code = hash_code(p_name + c_code, 6)
    if p_code not in prov_seen:
        prov_seen[p_code] = {
            'id': prov_id,
            'country_id': country_id,
            'code': p_code,
            'name': p_name,
            'created_at': now,
            'updated_at': now
        }
        prov_id += 1
    province_id = prov_seen[p_code]['id']

    # ---------- City ----------
    city_code_str = generate_city_code(c_code, p_name, city, city_used_codes)

    cities_data.append({
        'id': city_id,
        'code': city_code_str,
        'city_en': city,
        'province_id': province_id,
        'country_id': country_id,
        'latitude': row['latitude'],
        'longitude': row['longitude'],
        'created_at': now,
        'updated_at': now
    })
    city_id += 1

# ---------- Convert to DataFrames ----------
provinces_df = pd.DataFrame(prov_seen.values())
cities_df = pd.DataFrame(cities_data)

# ---------- Save CSV ----------
os.makedirs(OUT_DIR, exist_ok=True)
countries_df.to_csv(os.path.join(OUT_DIR, 'countries.csv'), index=False)
provinces_df.to_csv(os.path.join(OUT_DIR, 'provinces.csv'), index=False)
cities_df.to_csv(os.path.join(OUT_DIR, 'cities.csv'), index=False)

# ---------- Summary ----------
total_countries = len(countries_df)
total_provinces = len(provinces_df)
total_cities = len(cities_df)
total_collisions = sum([v for v in city_used_codes.values() if v>0])

print("\n✅ Semua file master berhasil dibuat di folder:", OUT_DIR)
print(f"   • countries.csv  ({total_countries} rows)")
print(f"   • provinces.csv  ({total_provinces} rows)")
print(f"   • cities.csv     ({total_cities} rows)")
print(f"⚠️  Total city code collision ditangani: {total_collisions}")
