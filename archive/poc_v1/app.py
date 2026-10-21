import json
import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, render_template, send_from_directory

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "sdss.db"
SEED_PATH = ROOT / "data" / "kecamatan_dummy.json"
GEOJSON_NAME = "id3309_boyolali.geojson"

app = Flask(__name__)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS kecamatan (
            nama TEXT PRIMARY KEY,
            populasi_sapi INTEGER NOT NULL,
            kasus INTEGER NOT NULL,
            cakupan_vaksin INTEGER NOT NULL,
            curah_hujan_mm INTEGER NOT NULL,
            risk_score REAL NOT NULL,
            risk_level TEXT NOT NULL,
            penjelasan TEXT NOT NULL
        )
        """
    )
    rows = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    conn.executemany(
        """
        INSERT OR REPLACE INTO kecamatan
        (nama, populasi_sapi, kasus, cakupan_vaksin, curah_hujan_mm,
         risk_score, risk_level, penjelasan)
        VALUES
        (:nama, :populasi_sapi, :kasus, :cakupan_vaksin, :curah_hujan_mm,
         :risk_score, :risk_level, :penjelasan)
        """,
        rows,
    )
    conn.commit()
    conn.close()


@app.route("/")
def index():
    return render_template("map.html")


@app.route("/api/kecamatan")
def api_kecamatan():
    rows = get_db().execute(
        """
        SELECT nama, populasi_sapi, kasus, cakupan_vaksin, curah_hujan_mm,
               risk_score, risk_level, penjelasan
        FROM kecamatan
        ORDER BY risk_score DESC, nama
        """
    ).fetchall()
    return jsonify({"data": [dict(r) for r in rows], "sumber": "dummy_sintetis"})


@app.route("/geojson/" + GEOJSON_NAME)
def geojson_file():
    return send_from_directory(ROOT, GEOJSON_NAME)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
