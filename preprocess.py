import pandas as pd
import holidays

def monthly_aggregate(connection):
    # 1. Ambil data penjualan dari database
    df = pd.read_sql("SELECT * FROM penjualan", connection)

    # pd.set_option("display.max_columns", None)
    # pd.set_option("display.width", None)

    # print(df.head(10)) 

    # 2. Pastikan kolom tanggal datetime
    df["tanggal"] = pd.to_datetime(df["tanggal"], errors="coerce")

    # pd.set_option("display.max_columns", None)
    # pd.set_option("display.width", None)

    # print(df.head(10))

    # 3. Buat kolom Bulan (YYYY-MM)
    unique_dates = df["tanggal"].sort_values().unique()[:50]
    print(unique_dates)

    df["Bulan"] = df["tanggal"].dt.to_period("M").astype(str)

    # ===== Total Penjualan per Bulan & Produk =====
    total_sales = (
        df.groupby(["Bulan", "nama_produk"], as_index=False)
          .agg({"jumlah": "sum"})
          .rename(columns={"jumlah": "Total Penjualan"})
    )

    # print("===== total_sales =====")
    # print(total_sales.head(20))

    # ===== Harga Rata-Rata per Bulan & Produk =====
    avg_price = (
        df.groupby(["Bulan", "nama_produk"], as_index=False)
          .agg({"harga": "mean"})
          .rename(columns={"harga": "Harga Rata-Rata"})
    )
    avg_price["Harga Rata-Rata"] = avg_price["Harga Rata-Rata"].round(0).astype(int)

    # ===== Persentase Online per Bulan & Produk =====
    online_percentage = (
        df.groupby(["Bulan", "nama_produk"], as_index=False)
          .agg(
              total_orders=("jumlah", "sum"),
              online_orders=("saluran_penjualan", 
                             lambda x: (x * df.loc[x.index, "jumlah"]).sum())
          )
    )
    online_percentage["Persentase Online (%)"] = (
        online_percentage["online_orders"] / online_percentage["total_orders"] * 100
    ).round(2)
    online_percentage = online_percentage[["Bulan", "nama_produk", "Persentase Online (%)"]]

    # ===== Persentase Hari Libur (pake pandas holidays) =====
    years_in_data = df["tanggal"].dt.year.unique()
    indo_holidays = holidays.country_holidays("ID", years=years_in_data)

    full_dates = pd.DataFrame({
        "tanggal": pd.date_range(start=df["tanggal"].min(), end=df["tanggal"].max(), freq="D")
    })
    full_dates["HARI LIBUR"] = full_dates["tanggal"].apply(
        lambda x: 1 if (x in indo_holidays or x.weekday() == 6) else 0
    )

    holiday_percentage = (
        full_dates
        .groupby(full_dates["tanggal"].dt.to_period("M"))
        .agg(
            total_days=("tanggal", "count"),
            holiday_days=("HARI LIBUR", "sum")
        )
        .reset_index()
    )
    holiday_percentage["Persentase Hari Libur (%)"] = (
        holiday_percentage["holiday_days"] / holiday_percentage["total_days"] * 100
    ).round(2)
    holiday_percentage.rename(columns={"tanggal": "Bulan"}, inplace=True)
    holiday_percentage["Bulan"] = holiday_percentage["Bulan"].astype(str)
    holiday_percentage = holiday_percentage[["Bulan", "Persentase Hari Libur (%)"]]

    # ===== Gabungkan Semua =====
    final_df = (
        total_sales
        .merge(avg_price, on=["Bulan", "nama_produk"], how="left")
        .merge(online_percentage, on=["Bulan", "nama_produk"], how="left")
        .merge(holiday_percentage, on="Bulan", how="left")
    )

    # Urutkan hasil
    final_df.sort_values(by=["Bulan", "nama_produk"], inplace=True)

    return final_df
