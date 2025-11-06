import statsmodels.api as sm
import numpy as np
import pandas as pd
from sklearn.metrics import mean_squared_error
import pandas as pd
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error
from statsmodels.tsa.statespace.sarimax import SARIMAX

def run_arimax(df, produk="SP"):
     # === 1️⃣ Filter produk ===
    df_prod = df[df["Produk"] == produk].copy()

    if df_prod.empty:
        raise ValueError(f"Tidak ada data untuk produk '{produk}'.")

    # === 2️⃣ Format tanggal dan urutkan ===
    df_prod["Bulan"] = pd.to_datetime(df_prod["Bulan"])
    df_prod = df_prod.sort_values("Bulan")

    # === 3️⃣ Log-transform target ===
    df_prod["log_sales"] = np.log1p(df_prod["Total Penjualan"])

    # === 4️⃣ Pilih kolom relevan ===
    df_prod = df_prod[
        ["Bulan", "Total Penjualan", "log_sales",
         "Harga Rata-Rata", "Persentase Online (%)", "Persentase Hari Libur (%)"]
    ].reset_index(drop=True)

    # === 5️⃣ Split train/test (80/20) ===
    train_size = int(len(df_prod) * 0.8)
    train, test = df_prod.iloc[:train_size], df_prod.iloc[train_size:]

    # === 6️⃣ Endogen & eksogen ===
    endog_train = train["log_sales"]
    endog_test = test["log_sales"]
    exog_train = train[["Harga Rata-Rata", "Persentase Online (%)", "Persentase Hari Libur (%)"]]
    exog_test = test[["Harga Rata-Rata", "Persentase Online (%)", "Persentase Hari Libur (%)"]]

    # === 7️⃣ Walk-forward ARIMAX ===
    history_y = list(endog_train)
    history_X = exog_train.copy()
    predictions_log = []

    order = (1, 1, 2)

    for t in range(len(endog_test)):
        model = SARIMAX(history_y, exog=history_X, order=order,
                        enforce_stationarity=False, enforce_invertibility=False)
        model_fit = model.fit(disp=False)

        # Forecast one step ahead
        yhat_log = model_fit.forecast(steps=1, exog=exog_test.iloc[t:t+1])
        predictions_log.append(yhat_log.values[0])

        # Update history
        history_y.append(endog_test.iloc[t])
        history_X = pd.concat([history_X, exog_test.iloc[t:t+1]])

    # === 8️⃣ Transform back to original scale ===
    predictions = np.expm1(predictions_log)
    actual = np.expm1(endog_test.values)

    # === 9️⃣ Evaluate ===
    mae = mean_absolute_error(actual, predictions)
    mse = mean_squared_error(actual, predictions)
    rmse = np.sqrt(mse)
    mape = np.mean(np.abs((actual - predictions) / actual)) * 100

    # === 🔟 Prepare results ===
    forecast_df = pd.DataFrame({
        "Bulan": test["Bulan"].values,
        "Actual": actual,
        "Predicted": predictions
    })

    metrics = {
        "MAE": round(mae, 2),
        "RMSE": round(rmse, 2),
        "MAPE": f"{mape:.2f}%"
    }

    return forecast_df, metrics


def forecast_next_3_months(df, produk="SP"):
    """
    Forecast next 3 months using ARIMAX model.
    Requires columns: ['Bulan', 'Produk', 'Total Penjualan',
                       'Harga Rata-Rata', 'Persentase Online (%)', 'Persentase Hari Libur (%)']
    """
    # === 1️⃣ Filter produk ===
    df_prod = df[df["Produk"] == produk].copy()
    if df_prod.empty:
        raise ValueError(f"Tidak ada data untuk produk '{produk}'.")

    # === 2️⃣ Format tanggal dan urutkan ===
    df_prod["Bulan"] = pd.to_datetime(df_prod["Bulan"])
    df_prod = df_prod.sort_values("Bulan")

    # === 3️⃣ Log-transform ===
    df_prod["log_sales"] = np.log1p(df_prod["Total Penjualan"])

    # === 4️⃣ Siapkan variabel ===
    endog = df_prod["log_sales"]
    exog = df_prod[["Harga Rata-Rata", "Persentase Online (%)", "Persentase Hari Libur (%)"]]

    # === 5️⃣ Fit final model on all data ===
    order = (1, 1, 2)
    model = SARIMAX(endog, exog=exog, order=order,
                    enforce_stationarity=False, enforce_invertibility=False)
    model_fit = model.fit(disp=False)

    # === 6️⃣ Buat future 3 bulan ===
    last_date = df_prod["Bulan"].max()
    future_dates = pd.date_range(last_date + pd.offsets.MonthBegin(), periods=3, freq='MS')

    # === 7️⃣ Asumsikan variabel eksogen tetap dari bulan terakhir ===
    last_exog = exog.iloc[-1]
    future_exog = pd.DataFrame([last_exog.values] * 3, columns=exog.columns)

    # === 8️⃣ Forecast ===
    forecast_log = model_fit.forecast(steps=3, exog=future_exog)
    forecast_values = np.expm1(forecast_log)

    # === 9️⃣ Return hasil ===
    forecast_df = pd.DataFrame({
        "Bulan": future_dates,
        "Predicted": forecast_values
    })

    return forecast_df

    # df = df.sort_values("date")
    # train = df[:-3]
    # test = df[-3:]

    # model = sm.tsa.statespace.SARIMAX(train["sales"], order=(1,1,1), seasonal_order=(1,1,0,12)).fit()
    # forecast = model.forecast(steps=len(test))
    
    # rmse = np.sqrt(mean_squared_error(test["sales"], forecast))
    
    # forecast_df = pd.DataFrame({
    #     "date": test["date"].values,
    #     "actual": test["sales"].values,
    #     "predicted": forecast.values
    # })
    # return forecast_df, {"RMSE": round(rmse, 3)}
