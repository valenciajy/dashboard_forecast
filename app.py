from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import check_password_hash
import mysql.connector
from tensorflow.keras.models import load_model
import os
import pandas as pd
import joblib
from db import get_db_connection 
from upload_app import transform_sales, save_to_db
from preprocess import monthly_aggregate
import joblib
import pandas as pd
from flask import Flask, request, jsonify
import numpy as np
import uuid
from werkzeug.utils import secure_filename
# from app.services import forecast_service
from models.arimax_model import run_arimax, forecast_next_3_months
import io
import base64
import matplotlib.pyplot as plt

app = Flask(__name__)
app.secret_key = "rahasia_super"  # ganti dengan random key

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"  # kalau belum login, diarahkan ke /login

# model User untuk Flask-Login
class User(UserMixin):
    def __init__(self, id, username, password):
        self.id = id
        self.username = username
        self.password = password

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    user = cursor.fetchone()
    conn.close()
    if user:
        return User(user['id'], user['username'], user['password'])
    return None

# ROUTES
@app.route('/')
def home():
    return redirect(url_for('dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == "POST":
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            user_obj = User(user['id'], user['username'], user['password'])
            login_user(user_obj)
            return redirect(url_for('dashboard'))
        else:
            error = "Username atau password salah!"
    return render_template('login.html', error=error)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template("index.html")

# @app.route('/api/prediksi')
# @login_required
# def prediksi():
#     conn = get_db_connection()
#     cursor = conn.cursor(dictionary=True)
#     cursor.execute("SELECT * FROM hasil_prediksi")
#     result = cursor.fetchall()
#     conn.close()
#     return jsonify(result)

UPLOAD_FOLDER = "data"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

@app.route("/upload", methods=["POST"])
def upload_file():
    try:
        if "file" not in request.files:
            return jsonify({"message": "❌ No file part"}), 400

        file = request.files["file"]
        if file.filename == "":
            return jsonify({"message": "❌ No selected file"}), 400
        
        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)

        file.save(filepath)

        df = transform_sales(filepath)

        print("First 5 rows:\n", df.head().to_string())

        # Debug print
        print("\n========== DEBUG UPLOAD ==========")
        print("Filepath:", filepath)
        print("DataFrame shape:", df.shape)
        print("First 5 rows:\n", df.head().to_string())
        print("==================================\n")

        rows_saved = save_to_db(df)

        return jsonify({
            "message": f"✅ File uploaded ({rows_saved} rows saved, duplicates not inserted)",
            "rows_saved": rows_saved
        })

    except Exception as e:
        import traceback
        traceback.print_exc()   # print full error to terminal
        return jsonify({"message": f"❌ Upload error: {str(e)}"}), 500

@app.route("/forecast", methods=["GET"])
def forecast_sales():
    conn = get_db_connection()

    # 1️⃣ Load the latest data from your DB
    df = monthly_aggregate(conn)  # make sure this returns a DataFrame with columns 'date' and 'sales'
    
    conn.close()

    print(df.columns.tolist())
    print(df.head())

    # df = df.rename(columns={
    #     "Bulan": "Bulan",
    #     "nama_produk": "Produk",
    #     "Total Penjualan": "sales"
    # })

    df = df.rename(columns={
        "nama_produk": "Produk",
        "Bulan": "Bulan",

    })

    # 2️⃣ Run forecasting
    forecast_df, metrics = run_arimax(df, produk="SP")
    print(forecast_df)

    # Return as JSON
    return jsonify({
        "forecast": forecast_df.to_dict(orient="records"),
        "metrics": metrics,
        # "plot": f"data:image/png;base64,{image_base64}"
    })

# @app.route("/forecast_future", methods=["GET"])
# def forecast_future():
#     conn = get_db_connection()
#     df = monthly_aggregate(conn)

#     df = df.rename(columns={
#         "Bulan": "Bulan",
#         "nama_produk": "Produk",
#         # "Total Penjualan": "Total Penjualan"
#     })

#     produk = "SP"

#     # 1️⃣ Get last 6 months of actual data
#     df["Bulan"] = pd.to_datetime(df["Bulan"])
#     df = df.sort_values("Bulan")
#     recent_actual = df[df["Produk"] == produk].iloc[-6:][["Bulan", "Total Penjualan"]].copy()
#     recent_actual.rename(columns={"Total Penjualan": "Actual"}, inplace=True)

#     # 2️⃣ Forecast next 3 months
#     future_forecast = forecast_next_3_months(df, produk)
#     future_forecast["Actual"] = None  # no actuals for future

#     # 3️⃣ Combine historical and forecast
#     combined = pd.concat([recent_actual, future_forecast], ignore_index=True)

#     # 4️⃣ Return JSON for frontend
#     return jsonify({
#         "forecast": combined.to_dict(orient="records")
#     })

@app.route("/forecast_future", methods=["GET"])
def forecast_future():
    conn = get_db_connection()
    df = monthly_aggregate(conn)

    # ✅ Ensure all columns have the correct names
    df = df.rename(columns={
        "Bulan": "Bulan",
        "nama_produk": "Produk",
        "Total Penjualan": "Total Penjualan"
    })

    produk = "SP"

    # ✅ Convert and sort by date
    df["Bulan"] = pd.to_datetime(df["Bulan"])
    df = df.sort_values("Bulan")

    # ✅ Get last 6 months of actual data
    recent_actual = (
        df[df["Produk"] == produk]
        .iloc[-6:][["Bulan", "Total Penjualan"]]
        .copy()
    )
    recent_actual.rename(columns={"Total Penjualan": "Actual"}, inplace=True)

    # ✅ Forecast next 3 months
    future_forecast = forecast_next_3_months(df, produk)
    future_forecast["Actual"] = None  # No actuals for the future

    # ✅ Combine both
    combined = pd.concat([recent_actual, future_forecast], ignore_index=True)

    # ✅ Convert timestamps to strings for JSON serialization
    combined["Bulan"] = combined["Bulan"].dt.strftime("%Y-%m")

    # ✅ Return data
    return jsonify({
        "forecast": combined.to_dict(orient="records")
    })

# @app.route("/debug_upload_preview", methods=["POST"])
# def debug_upload_preview():
#     if "file" not in request.files:
#         return jsonify({"message": "No file part"}), 400
#     file = request.files["file"]
#     if file.filename == "":
#         return jsonify({"message": "No selected file"}), 400

#     filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
#     file.save(filepath)

#     # Parse file but don't save
#     from upload_app import transform_sales
#     df = transform_sales(filepath)

#     # Convert first N rows to JSON preview
#     preview_rows = df.head(20).to_dict(orient="records")
#     debug_info = getattr(df, "_debug_info", {})

#     return jsonify({
#         "message": "Preview only – no data saved",
#         "rows_previewed": len(preview_rows),
#         "preview": preview_rows,
#         "debug": debug_info
#     })

# @app.route("/forecast", methods=["POST"])
# def forecast():
#     data = request.get_json()
#     product = data.get("product")
#     horizon = data.get("steps", 3)  # default 3 bulan

#     try:
#         model_path = f"models/sarimax_{product}.pkl"
#         model = joblib.load(model_path)

#         # Ambil tanggal terakhir dari model
#         last_date = model.data.dates[-1]

#         # Buat future dates
#         future_dates = pd.date_range(start=last_date + pd.offsets.MonthBegin(),
#                                      periods=horizon, freq="MS")

#         if model.model.exog_names is not None:
#             # --- MODEL DILATIH DENGAN EXOG ---
#             last_exog = model.model.data.orig_exog[-1:]
#             future_exog = pd.DataFrame(
#                 np.repeat(last_exog.values, horizon, axis=0),
#                 columns=model.model.exog_names,
#                 index=future_dates
#             )
#         else:
#             # --- MODEL TANPA EXOG ---
#             future_exog = None

#         forecast_res = model.get_forecast(steps=horizon, exog=future_exog)
#         forecast = forecast_res.predicted_mean.tolist()
#         conf_int = forecast_res.conf_int().values.tolist()

#         return jsonify({
#             "status": "success",
#             "product": product,
#             "forecast": forecast,
#             "conf_int": conf_int
#         })
#     except Exception as e:
#         return jsonify({"status": "error", "message": str(e)})
    
@app.route("/arima", methods=["GET"])
def arima_eval():
    df = monthly_aggregate_from_db()
    forecast_df, metrics_df = walk_forward_arima(df)

    return jsonify({
        "forecast_results": forecast_df.to_dict(orient="records"),
        "metrics": metrics_df.to_dict(orient="records")
    })

# @app.route("/debug_monthly")
# def debug_monthly():
#     conn = get_db_connection()
#     df = monthly_aggregate(conn)
#     conn.close()
#     # show first 50 rows as HTML
#     return df.head(50).to_html()

@app.route("/run", methods=["GET"])
def run_forecast():
    model_name = request.args.get("model", "sarimax")
    forecast_df, metrics = forecast_service.run_forecast(model_name)
    return jsonify({
        "model": model_name,
        "forecast": forecast_df.to_dict(orient="records"),
        "metrics": metrics
    })



if __name__ == "__main__":
    print("✅ Available routes:")
    for rule in app.url_map.iter_rules():
        print(rule)
    app.run(debug=True)

# if __name__ == "__main__":
#     final_df = monthly_aggregate_from_db()

#     print("✅ Final preprocessed dataset:")
#     print(final_df.head(20).to_string())

#     forecast_df, metrics_df = walk_forward_arima(final_df)

#     print("\n=== Forecast Results ===")
#     print(forecast_df.head(20).to_string())

#     print("\n=== Metrics ===")
#     print(metrics_df)

