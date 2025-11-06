import os
import pandas as pd
import mysql.connector
from flask import Flask, request, jsonify

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def transform_sales(filepath):
    # Read Excel/CSV
    if filepath.endswith(".csv"):
        raw_df = pd.read_csv(filepath)
    else:
        raw_df = pd.read_excel(filepath)

    # Rename columns to col0, col1, ...
    raw_df.columns = [f"col{i}" for i in range(len(raw_df.columns))]

    # Helper to extract product rows
    def extract_product_rows(df, product_code, attr_name, qty_col, price_col, total_col):
        return pd.DataFrame({
            "NO. NOTA": df["col0"],
            "NAMA PELANGGAN": df["col1"],
            "TANGGAL": df["col2"],
            "NAMA PRODUK": product_code,
            "ATTRIBUTE": attr_name,
            "JUMLAH": pd.to_numeric(df[qty_col], errors='coerce').fillna(0).astype(int),
            "HARGA": pd.to_numeric(df[price_col], errors='coerce').fillna(0).astype(int),
            "TOTAL": pd.to_numeric(df[total_col], errors='coerce').fillna(0).astype(int)
        })

    # Extract for each type
    spray_df = extract_product_rows(raw_df, "SP", "SPRAY", "col3", "col4", "col5")
    refil_df = extract_product_rows(raw_df, "RF", "REFIL", "col6", "col7", "col8")
    mo_df    = extract_product_rows(raw_df, "MO", "MO", "col9", "col10", "col11")

    # Combine
    df = pd.concat([spray_df, refil_df, mo_df], ignore_index=True)

    # Clean data
    df["TANGGAL"] = pd.to_datetime(df["TANGGAL"], errors='coerce')
    # df = _parse_date_column(df, col="TANGGAL", dayfirst_prefer=True)
    # df["TANGGAL"] = fix_excel_dates(df["TANGGAL"])

    # Filter hanya baris dengan tanggal valid & no_nota valid
    df = df[
        (df["JUMLAH"] > 0) &
        (df["TOTAL"] > 0) &
        (~df["NO. NOTA"].astype(str).str.contains("PENJUALAN", case=False, na=False)) &
        (~df["NO. NOTA"].astype(str).str.startswith("TOTAL", na=False)) &
        (df["TANGGAL"].notna())
    ]

    # Add sales channel (online/offline flag)
    df["SALURAN PENJUALAN"] = df["NAMA PELANGGAN"].str.contains(
        "TOPED|SHOPEE|TIKTOK|TIK TOK|SP -|TP -|TT -",
        case=False, na=False
    ).astype(int)

    return df

# put near top of file with other imports
import numpy as np

def _clean_number(x):
    """Clean numeric fields safely."""
    if pd.isna(x):
        return np.nan
    s = str(x).strip()
    if s == "":
        return np.nan
    # remove non-digit except minus
    s = re.sub(r"[^\d\-]", "", s)
    if s == "":
        return np.nan
    try:
        return int(s)
    except Exception:
        try:
            return int(float(s))
        except Exception:
            return np.nan


def save_to_db(df):
    # koneksi ke database
    conn = mysql.connector.connect(
        host="localhost",
        user="root",          # ganti sesuai MySQL kamu
        password="",  # ganti sesuai MySQL kamu
        database="forecasting_db"    # ganti sesuai database kamu
    )
    cursor = conn.cursor()

    # query insert
    insert_query = """
        INSERT INTO penjualan 
        (no_nota, nama_pelanggan, tanggal, nama_produk, attribute, jumlah, harga, total, saluran_penjualan)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """

    check_query = """
        SELECT COUNT(*) FROM penjualan
        WHERE no_nota = %s AND nama_produk = %s AND attribute = %s
    """

    inserted_count = 0  # ✅ counter

    for _, row in df.iterrows():
        no_nota = None if pd.isna(row["NO. NOTA"]) else str(row["NO. NOTA"])
        nama_produk = None if pd.isna(row["NAMA PRODUK"]) else str(row["NAMA PRODUK"])
        attribute = None if pd.isna(row["ATTRIBUTE"]) else str(row["ATTRIBUTE"])

        # Check duplicate
        cursor.execute(check_query, (no_nota, nama_produk, attribute))
        exists = cursor.fetchone()[0]

        if exists == 0:
            cursor.execute(insert_query, (
                no_nota,
                None if pd.isna(row["NAMA PELANGGAN"]) else str(row["NAMA PELANGGAN"]),
                row["TANGGAL"].strftime("%Y-%m-%d") if not pd.isna(row["TANGGAL"]) else None,
                nama_produk,
                attribute,
                int(row["JUMLAH"]) if not pd.isna(row["JUMLAH"]) else 0,
                int(row["HARGA"]) if not pd.isna(row["HARGA"]) else 0,
                int(row["TOTAL"]) if not pd.isna(row["TOTAL"]) else 0,
                int(row["SALURAN PENJUALAN"]) if not pd.isna(row["SALURAN PENJUALAN"]) else 0
            ))
            inserted_count += 1  # ✅ only increment when inserted

    conn.commit()
    cursor.close()
    conn.close()

    return inserted_count


