import sys
from pathlib import Path

# Tambahkan src ke python path
src_dir = Path(__file__).resolve().parent / "src"
sys.path.insert(0, str(src_dir))

from app import app

if __name__ == "__main__":
    print("=" * 60)
    print("  🚀 Menjalankan SDSS PMK Boyolali (22 Kecamatan)...")
    print("  🌐 Buka di browser: http://127.0.0.1:5000")
    print("  Tekan CTRL + C di terminal untuk menghentikan server.")
    print("=" * 60)
    app.run(debug=True, port=5000)
