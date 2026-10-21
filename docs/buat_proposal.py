# -*- coding: utf-8 -*-
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = r"D:\Matkul\Semester 5\TA\GIS\Proposal_TA_SDSS_PMK_Boyolali.docx"
JUDUL = (
    "Perancangan Sistem Pendukung Keputusan Spasial (SDSS) Berbasis AI "
    "untuk Zonasi Risiko PMK pada Sapi di Kabupaten Boyolali"
)


def set_run_font(run, name="Times New Roman", size=12, bold=False, italic=False):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor(0, 0, 0)


def add_p(doc, text="", *, size=12, bold=False, italic=False, align="justify",
          space_after=6, space_before=0, first_line=True, center=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    if center or align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.first_line_indent = Cm(0)
    elif align == "left":
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.first_line_indent = Cm(0)
    elif align == "right":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pf.first_line_indent = Cm(0)
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.first_line_indent = Cm(1.25) if first_line and text else Cm(0)
    if text:
        run = p.add_run(text)
        set_run_font(run, size=size, bold=bold, italic=italic)
    return p


def add_heading_custom(doc, text, number=None):
    label = f"{number}  {text}" if number else text
    p = add_p(doc, label, size=12, bold=True, align="left", space_before=12,
              space_after=8, first_line=False)
    return p


def add_runs(p, parts):
    """parts: list of (text, bold, italic, size)"""
    for text, bold, italic, size in parts:
        run = p.add_run(text)
        set_run_font(run, size=size, bold=bold, italic=italic)


def shade_header(cell):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = tcPr.makeelement(qn("w:shd"), {
        qn("w:fill"): "1F4E79",
        qn("w:val"): "clear",
    })
    tcPr.append(shd)


def set_cell_text(cell, text, *, bold=False, size=10, center=False, white=False):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold)
    if white:
        run.font.color.rgb = RGBColor(255, 255, 255)


def make_table(doc, headers, rows, col_widths=None, header_size=9, body_size=8):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        set_cell_text(cell, h, bold=True, size=header_size, center=True, white=True)
        shade_header(cell)
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            set_cell_text(table.rows[r_i + 1].cells[c_i], str(val), size=body_size,
                          center=(c_i == 0))
    if col_widths:
        for row in table.rows:
            for i, w in enumerate(col_widths):
                row.cells[i].width = Cm(w)
    return table


def page_break(doc):
    doc.add_page_break()


def kv_line(doc, label, value):
    p = add_p(doc, "", align="left", first_line=False, space_after=2)
    add_runs(p, [
        (label, True, False, 12),
        (value, False, False, 12),
    ])


def main():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(3)
        sec.bottom_margin = Cm(3)
        sec.left_margin = Cm(3)
        sec.right_margin = Cm(3)
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    # ===== COVER =====
    add_p(doc, "PROPOSAL TUGAS AKHIR", size=16, bold=True, center=True,
          space_after=18, first_line=False)
    add_p(doc, JUDUL, size=14, bold=True, center=True, space_after=24, first_line=False)
    add_p(doc,
          "Proposal tugas akhir ini disusun untuk melengkapi sebagian persyaratan menjadi Ahli Madya",
          size=12, italic=True, center=True, space_after=24, first_line=False)
    add_p(doc, "Disusun oleh:", size=12, center=True, space_after=6, first_line=False)
    add_p(doc, "Arrijal Azzam Rosyid  (3.34.24.2.05)", size=12, bold=True,
          center=True, space_after=2, first_line=False)
    add_p(doc, "M. Naufal Arifki  (3.34.24.2.15)", size=12, bold=True,
          center=True, space_after=36, first_line=False)
    add_p(doc, "PROGRAM STUDI D3 TEKNIK INFORMATIKA", size=12, bold=True,
          center=True, space_after=0, first_line=False)
    add_p(doc, "JURUSAN TEKNIK ELEKTRO", size=12, bold=True, center=True,
          space_after=0, first_line=False)
    add_p(doc, "POLITEKNIK NEGERI SEMARANG", size=12, bold=True, center=True,
          space_after=0, first_line=False)
    add_p(doc, "2026", size=12, bold=True, center=True, space_after=0, first_line=False)

    page_break(doc)

    # ===== PERSETUJUAN =====
    add_p(doc, "HALAMAN PERSETUJUAN", size=14, bold=True, center=True,
          space_after=18, first_line=False)
    add_p(doc, f'Judul Tugas Akhir: "{JUDUL}"', align="left", first_line=False,
          space_after=12)

    add_p(doc, "Pelaksana I", bold=True, align="left", first_line=False, space_after=2)
    kv_line(doc, "Nama            : ", "Arrijal Azzam Rosyid")
    kv_line(doc, "NIM             : ", "3.34.24.2.05")
    kv_line(doc, "Program Studi   : ", "D3 Teknik Informatika")
    kv_line(doc, "Jurusan         : ", "Teknik Elektro")
    kv_line(doc, "Kelas           : ", "IK-3C")

    add_p(doc, "Pelaksana II", bold=True, align="left", first_line=False,
          space_before=10, space_after=2)
    kv_line(doc, "Nama            : ", "M. Naufal Arifki")
    kv_line(doc, "NIM             : ", "3.34.24.2.15")
    kv_line(doc, "Program Studi   : ", "D3 Teknik Informatika")
    kv_line(doc, "Jurusan         : ", "Teknik Elektro")
    kv_line(doc, "Kelas           : ", "IK-3C")

    add_p(doc, "Pembimbing", bold=True, align="left", first_line=False,
          space_before=10, space_after=2)
    kv_line(doc, "Pembimbing I    : ", "Wiktasari, S.T., M.Kom.")
    kv_line(doc, "Pembimbing II   : ", "Slamet Handoko, S.Kom., M.Kom.")

    add_p(doc, "Semarang, Oktober 2026", center=True, space_before=18,
          first_line=False)
    add_p(doc, "Pelaksana I                              Pelaksana II",
          center=True, space_before=24, first_line=False, space_after=36)
    add_p(doc, "Arrijal Azzam Rosyid                    M. Naufal Arifki",
          center=True, first_line=False, space_after=0)
    add_p(doc, "NIM. 3.34.24.2.05                       NIM. 3.34.24.2.15",
          center=True, first_line=False, space_after=18)

    add_p(doc, "Menyetujui,", center=True, first_line=False)
    add_p(doc, "Pembimbing I                            Pembimbing II",
          center=True, space_before=12, first_line=False, space_after=36)
    add_p(doc, "Wiktasari, S.T., M.Kom.                 Slamet Handoko, S.Kom., M.Kom.",
          center=True, first_line=False, space_after=0)
    add_p(doc, "NIP. 198703272019032012                 NIP. 197501302001121001",
          center=True, first_line=False, space_after=18)

    add_p(doc, "Mengetahui,", center=True, first_line=False)
    add_p(doc, "Ketua Program Studi D3 Teknik Informatika", center=True,
          first_line=False, space_after=36)
    add_p(doc, "Idhawati Hestiningsih, S.Kom., M.Kom.", center=True,
          first_line=False, space_after=0)
    add_p(doc, "NIP. 197711192008012012", center=True, first_line=False)

    page_break(doc)

    # ===== FORM 1 =====
    add_p(doc, "SURAT PERMOHONAN TUGAS AKHIR", size=14, bold=True, center=True,
          first_line=False)
    add_p(doc, "FORM-1", size=12, bold=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", align="left", first_line=False)
    add_p(doc, "Kepada Yth.", align="left", first_line=False, space_after=0)
    add_p(doc, "Ketua Program Studi D3 Teknik Informatika", align="left",
          first_line=False, space_after=0)
    add_p(doc, "Jurusan Teknik Elektro", align="left", first_line=False, space_after=0)
    add_p(doc, "Politeknik Negeri Semarang", align="left", first_line=False)
    add_p(doc, "Yang bertanda tangan di bawah ini, kami:", align="left",
          first_line=False)
    kv_line(doc, "Nama / NIM / Kelas  : ", "Arrijal Azzam Rosyid / 3.34.24.2.05 / IK-3C")
    kv_line(doc, "                     : ", "M. Naufal Arifki / 3.34.24.2.15 / IK-3C")
    add_p(doc, f'Judul TA: "{JUDUL}"', align="left", first_line=False, space_before=8)
    kv_line(doc, "Pembimbing I        : ", "Wiktasari, S.T., M.Kom. (NIP. 198703272019032012)")
    kv_line(doc, "Pembimbing II       : ", "Slamet Handoko, S.Kom., M.Kom. (NIP. 197501302001121001)")
    add_p(doc, "Mengajukan permohonan untuk melaksanakan tugas akhir.",
          align="left", first_line=False, space_before=8)
    add_p(doc, "Pemohon I                               Pemohon II",
          center=True, space_before=24, first_line=False, space_after=36)
    add_p(doc, "Arrijal Azzam Rosyid                    M. Naufal Arifki",
          center=True, first_line=False, space_after=0)
    add_p(doc, "NIM. 3.34.24.2.05                       NIM. 3.34.24.2.15",
          center=True, first_line=False)

    page_break(doc)

    # ===== FORM 2 =====
    add_p(doc, "SURAT KESANGGUPAN SEBAGAI PEMBIMBING TUGAS AKHIR", size=14,
          bold=True, center=True, first_line=False)
    add_p(doc, "FORM-2", size=12, bold=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", align="left", first_line=False)
    add_p(doc, "Yang bertanda tangan di bawah ini, saya:", align="left",
          first_line=False)
    kv_line(doc, "Pembimbing I  : ", "Wiktasari, S.T., M.Kom.")
    kv_line(doc, "NIP           : ", "198703272019032012")
    add_p(doc, "Tidak keberatan dan sanggup untuk membimbing mahasiswa:",
          align="left", first_line=False, space_before=8)
    kv_line(doc, "Nama / NIM / Kelas  : ", "Arrijal Azzam Rosyid / 3.34.24.2.05 / IK-3C")
    kv_line(doc, "                     : ", "M. Naufal Arifki / 3.34.24.2.15 / IK-3C")
    add_p(doc, "Dalam menyelesaikan Tugas Akhir dengan judul:", align="left",
          first_line=False, space_before=8)
    add_p(doc, f'"{JUDUL}"', italic=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", center=True, space_before=18, first_line=False)
    add_p(doc, "Pembimbing I", center=True, first_line=False, space_after=36)
    add_p(doc, "Wiktasari, S.T., M.Kom.", center=True, first_line=False, space_after=0)
    add_p(doc, "NIP. 198703272019032012", center=True, first_line=False)

    page_break(doc)

    # ===== FORM 3 =====
    add_p(doc, "SURAT KESANGGUPAN SEBAGAI PEMBIMBING TUGAS AKHIR", size=14,
          bold=True, center=True, first_line=False)
    add_p(doc, "FORM-3", size=12, bold=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", align="left", first_line=False)
    add_p(doc, "Yang bertanda tangan di bawah ini, saya:", align="left",
          first_line=False)
    kv_line(doc, "Pembimbing II : ", "Slamet Handoko, S.Kom., M.Kom.")
    kv_line(doc, "NIP           : ", "197501302001121001")
    add_p(doc, "Tidak keberatan dan sanggup untuk membimbing mahasiswa:",
          align="left", first_line=False, space_before=8)
    kv_line(doc, "Nama / NIM / Kelas  : ", "Arrijal Azzam Rosyid / 3.34.24.2.05 / IK-3C")
    kv_line(doc, "                     : ", "M. Naufal Arifki / 3.34.24.2.15 / IK-3C")
    add_p(doc, "Dalam menyelesaikan Tugas Akhir dengan judul:", align="left",
          first_line=False, space_before=8)
    add_p(doc, f'"{JUDUL}"', italic=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", center=True, space_before=18, first_line=False)
    add_p(doc, "Pembimbing II", center=True, first_line=False, space_after=36)
    add_p(doc, "Slamet Handoko, S.Kom., M.Kom.", center=True, first_line=False,
          space_after=0)
    add_p(doc, "NIP. 197501302001121001", center=True, first_line=False)

    page_break(doc)

    # ===== FORM 4 =====
    add_p(doc, "SURAT PERNYATAAN PENJAMINAN KARYA TUGAS AKHIR", size=14,
          bold=True, center=True, first_line=False)
    add_p(doc, "FORM-4", size=12, bold=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", align="left", first_line=False)
    add_p(doc, "Yang bertanda tangan di bawah ini:", align="left", first_line=False)
    kv_line(doc, "Nama / NIM / Kelas  : ", "Arrijal Azzam Rosyid / 3.34.24.2.05 / IK-3C")
    kv_line(doc, "Jurusan             : ", "Teknik Elektro")
    kv_line(doc, "Program Studi       : ", "D3 Teknik Informatika")
    add_p(doc,
          f'Saya menyatakan dengan sesungguhnya bahwa tugas akhir dengan judul "{JUDUL}" '
          "yang dibuat untuk melengkapi sebagian persyaratan menjadi Ahli Madya pada "
          "Program Studi D3 Teknik Informatika Jurusan Teknik Elektro Politeknik Negeri Semarang, "
          "sejauh yang saya ketahui bukan merupakan tiruan atau duplikasi dari tugas akhir yang "
          "sudah dipublikasikan dan/atau pernah dipakai untuk mendapatkan gelar Ahli Madya di "
          "lingkungan Politeknik Negeri Semarang maupun di perguruan tinggi atau instansi manapun, "
          "kecuali bagian yang sumber informasinya dicantumkan sebagaimana mestinya.",
          space_before=8)
    add_p(doc, "Semarang, Oktober 2026", center=True, space_before=18, first_line=False)
    add_p(doc, "Mahasiswa,", center=True, first_line=False, space_after=36)
    add_p(doc, "Arrijal Azzam Rosyid", center=True, first_line=False, space_after=0)
    add_p(doc, "NIM. 3.34.24.2.05", center=True, first_line=False)

    page_break(doc)

    # ===== FORM 5 =====
    add_p(doc, "SURAT PERNYATAAN PENJAMINAN KARYA TUGAS AKHIR", size=14,
          bold=True, center=True, first_line=False)
    add_p(doc, "FORM-5", size=12, bold=True, center=True, first_line=False)
    add_p(doc, "Semarang, Oktober 2026", align="left", first_line=False)
    add_p(doc, "Yang bertanda tangan di bawah ini:", align="left", first_line=False)
    kv_line(doc, "Nama / NIM / Kelas  : ", "M. Naufal Arifki / 3.34.24.2.15 / IK-3C")
    kv_line(doc, "Jurusan             : ", "Teknik Elektro")
    kv_line(doc, "Program Studi       : ", "D3 Teknik Informatika")
    add_p(doc,
          f'Saya menyatakan dengan sesungguhnya bahwa tugas akhir dengan judul "{JUDUL}" '
          "yang dibuat untuk melengkapi sebagian persyaratan menjadi Ahli Madya pada "
          "Program Studi D3 Teknik Informatika Jurusan Teknik Elektro Politeknik Negeri Semarang, "
          "sejauh yang saya ketahui bukan merupakan tiruan atau duplikasi dari tugas akhir yang "
          "sudah dipublikasikan dan/atau pernah dipakai untuk mendapatkan gelar Ahli Madya di "
          "lingkungan Politeknik Negeri Semarang maupun di perguruan tinggi atau instansi manapun, "
          "kecuali bagian yang sumber informasinya dicantumkan sebagaimana mestinya.",
          space_before=8)
    add_p(doc, "Semarang, Oktober 2026", center=True, space_before=18, first_line=False)
    add_p(doc, "Mahasiswa,", center=True, first_line=False, space_after=36)
    add_p(doc, "M. Naufal Arifki", center=True, first_line=False, space_after=0)
    add_p(doc, "NIM. 3.34.24.2.15", center=True, first_line=False)

    page_break(doc)

    # ===== 1 LATAR BELAKANG =====
    add_heading_custom(doc, "LATAR BELAKANG", "1")
    add_p(doc,
          "Penyakit Mulut dan Kuku (PMK) atau Foot and Mouth Disease (FMD) merupakan "
          "penyakit infeksi virus akut yang sangat menular pada hewan berkuku genap, "
          "terutama sapi. Wabah PMK berdampak langsung pada perekonomian peternakan, "
          "lalu lintas ternak, dan ketahanan pangan. Kabupaten Boyolali sebagai salah "
          "satu pusat populasi serta produsen sapi potong dan perah di Jawa Tengah "
          "memiliki kerentanan tinggi terhadap penyebaran wabah antar kecamatan.")
    add_p(doc,
          "Pemetaan sebaran dan mitigasi risiko PMK di tingkat daerah masih banyak "
          "bersifat deskriptif dan lambat merespons dinamika lapangan. Peta konvensional "
          "umumnya hanya menampilkan batas wilayah atau titik kasus, tanpa menghasilkan "
          "skor risiko, prioritas vaksinasi, maupun alasan mengapa suatu wilayah masuk "
          "zona merah. Akibatnya, alokasi vaksin, tenaga, dan pembatasan lalu lintas "
          "ternak berpotensi kurang tepat sasaran.")
    add_p(doc,
          "Spatial Decision Support System (SDSS) yang menggabungkan analitik geospasial "
          "(GIS), prediksi berbasis Machine Learning, dan Explainable AI (XAI) dapat "
          "menjadi alat bantu operasional bagi dinas peternakan. Sebagian besar riset "
          "PMK di Indonesia masih berhenti pada pemodelan statistik atau peta sebaran, "
          "dan belum merancang sistem pendukung keputusan spasial yang utuh untuk "
          "pengguna di daerah (Salman et al., 2025; Krisnawijaya et al., 2025).")
    add_p(doc,
          "Berdasarkan urgensi mitigasi wabah, kebutuhan peta zonasi yang dapat diperbarui, "
          "serta kesenjangan antara model epidemiologi dan perangkat lunak operasional, "
          f"diajukan Tugas Akhir dengan judul \"{JUDUL}\". Lingkup pekerjaan dibatasi "
          "sebagai prototipe web untuk Kabupaten Boyolali, sesuai kapasitas Tugas Akhir "
          "jenjang Diploma 3.")

    # ===== 2 RUMUSAN =====
    add_heading_custom(doc, "PERUMUSAN MASALAH", "2")
    add_p(doc, "Berdasarkan latar belakang tersebut, rumusan masalah Tugas Akhir ini adalah:",
          first_line=True)
    items = [
        "Bagaimana merancang dan membangun arsitektur Spatial Decision Support System (SDSS) berbasis web untuk pemetaan zonasi risiko PMK pada sapi di Kabupaten Boyolali?",
        "Bagaimana menerapkan model Machine Learning dan analitik geospasial untuk mengklasifikasikan tingkat risiko penularan PMK pada tingkat kecamatan?",
        "Bagaimana menampilkan elemen Explainable AI (XAI) pada sistem pendukung keputusan agar rekomendasi zonasi dan prioritas vaksinasi dapat dipahami secara transparan oleh petugas dinas peternakan?",
    ]
    for i, t in enumerate(items, 1):
        add_p(doc, f"{i}. {t}", first_line=False, space_after=6)

    # ===== 3 BATASAN =====
    add_heading_custom(doc, "BATASAN MASALAH", "3")
    add_p(doc, "Agar pengerjaan tetap realistis untuk Tugas Akhir D3, lingkup dibatasi sebagai berikut:",
          first_line=True)
    batasans = [
        "Sistem yang dikembangkan berupa prototipe web Spatial Decision Support System (SDSS), bukan aplikasi mobile native dan bukan sistem informasi nasional.",
        "Wilayah studi hanya Kabupaten Boyolali. Unit analisis spasial utama adalah kecamatan. Batas desa pada GeoJSON dipakai sebagai data pendukung, bukan sebagai unit prediksi awal.",
        "Sumber data diutamakan data sekunder: batas administrasi (GeoJSON), data populasi ternak BPS, parameter iklim publik (BMKG atau layanan cuaca terbuka), serta data kasus PMK apabila diperoleh dari Dinas Pertanian/Peternakan atau iSIKHNAS.",
        "Apabila data kasus resmi iSIKHNAS atau dinas tidak dapat diakses dalam masa pengerjaan, digunakan dataset sintetis yang disusun berdasarkan parameter BPS, pola spasial pada literatur (termasuk temuan Salman et al., 2025 untuk Jawa Tengah), dan skenario wabah. Keterbatasan ini akan dinyatakan secara eksplisit pada laporan.",
        "Citra satelit, genomik virus, dan simulasi epidemiologi stokastik (misalnya InterSpread) tidak dikerjakan.",
        "Algoritma prediksi yang digunakan adalah Random Forest untuk klasifikasi zona risiko (rendah/sedang/tinggi). Penjelasan model menggunakan nilai kepentingan fitur dan SHAP pada tingkat kecamatan.",
        "Sistem berfungsi sebagai alat bantu analisis dan rekomendasi bagi petugas, bukan pengganti kewenangan otoritas veteriner.",
        "Evaluasi meliputi pengujian black-box, metrik klasifikasi (akurasi, presisi, recall, F1-score), dan uji penerimaan pengguna berskala terbatas, bukan uji dampak kebijakan nasional.",
    ]
    for t in batasans:
        add_p(doc, f"•  {t}", first_line=False, space_after=4)

    # ===== 4 TUJUAN =====
    add_heading_custom(doc, "TUJUAN", "4")
    add_p(doc, "Tujuan Tugas Akhir ini adalah:", first_line=True)
    tujuans = [
        "Membangun prototipe aplikasi Spatial Decision Support System (SDSS) berbasis web untuk pemetaan zonasi risiko PMK pada sapi di Kabupaten Boyolali.",
        "Menerapkan model Random Forest pada data spasial-tabular tingkat kecamatan sehingga sistem dapat mengklasifikasikan zona risiko dan menyusun prioritas penanganan atau vaksinasi.",
        "Mengintegrasikan Explainable AI (kepentingan fitur dan SHAP) pada antarmuka peta dan dashboard agar petugas dapat melihat alasan suatu wilayah masuk kategori risiko tertentu.",
    ]
    for i, t in enumerate(tujuans, 1):
        add_p(doc, f"{i}. {t}", first_line=False, space_after=6)

    # ===== 5 MANFAAT =====
    add_heading_custom(doc, "MANFAAT", "5")
    add_p(doc, "Bagi Dinas Pertanian/Peternakan Kabupaten Boyolali, prototipe ini membantu memetakan zona risiko secara visual dan menyusun prioritas intervensi berdasarkan skor, bukan hanya peta deskriptif.",
          first_line=True)
    add_p(doc, "Bagi peternak, peta zona dan peringatan wilayah berisiko dapat meningkatkan kewaspadaan serta mendorong pelaporan kasus lebih cepat.")
    add_p(doc, "Bagi pengembangan ilmu, pekerjaan ini menjadi contoh implementasi SDSS jenjang D3 yang menggabungkan GIS, klasifikasi Machine Learning, dan penjelasan model pada kasus kesehatan hewan.")

    # ===== 6 LANDASAN TEORI =====
    add_heading_custom(doc, "LANDASAN TEORI", "6")
    add_p(doc, "6.1  Penyakit Mulut dan Kuku (PMK)", bold=True, align="left",
          first_line=False, space_before=8)
    add_p(doc,
          "PMK disebabkan virus famili Picornaviridae genus Aphthovirus. Penularan berlangsung "
          "cepat melalui kontak langsung, aerosol, dan pergerakan ternak. Zonasi risiko dipakai "
          "untuk membedakan wilayah dengan tekanan wabah tinggi, sedang, dan rendah agar "
          "sumber daya pengendalian tidak disebar merata tanpa prioritas.")

    add_p(doc, "6.2  Spatial Decision Support System (SDSS)", bold=True, align="left",
          first_line=False, space_before=8)
    add_p(doc,
          "SDSS adalah sistem pendukung keputusan yang menempatkan data spasial, model analisis, "
          "dan antarmuka peta dalam satu alur kerja. Keluaran yang diharapkan bukan hanya peta, "
          "melainkan rekomendasi: wilayah mana yang diprioritaskan, mengapa, dan tindakan apa "
          "yang disarankan.")

    add_p(doc, "6.3  Geographic Information System (GIS) Web", bold=True, align="left",
          first_line=False, space_before=8)
    add_p(doc,
          "GIS web pada prototipe ini menggunakan peta interaktif Leaflet, data GeoJSON batas "
          "wilayah Boyolali, dan pewarnaan choropleth menurut kelas risiko. Basis data relasional "
          "(MySQL) menyimpan atribut nonspasial (populasi sapi, kasus, skor prediksi) yang "
          "digabung ke peta pada sisi klien.")

    add_p(doc, "6.4  Random Forest", bold=True, align="left", first_line=False,
          space_before=8)
    add_p(doc,
          "Random Forest adalah ensembel pohon keputusan yang cocok untuk data tabular dengan "
          "campuran peubah numerik. Beberapa studi prediksi wabah PMK menempatkan Random Forest "
          "pada performa yang kompetitif terhadap XGBoost dan SVM (Punyapornwithaya et al., 2022; "
          "Chen et al., 2020). Untuk D3, algoritma ini cukup kuat, relatif stabil, dan mudah "
          "dijelaskan melalui kepentingan fitur.")

    add_p(doc, "6.5  Explainable AI (SHAP)", bold=True, align="left", first_line=False,
          space_before=8)
    add_p(doc,
          "SHAP (SHapley Additive exPlanations) menaksir kontribusi setiap peubah terhadap "
          "prediksi suatu wilayah. Pada antarmuka, hasilnya diterjemahkan menjadi kalimat ringkas, "
          "misalnya zona tinggi karena kepadatan ternak dan riwayat kasus, sehingga petugas tidak "
          "hanya melihat warna peta.")

    # ===== 7 TINJAUAN =====
    add_heading_custom(doc, "TINJAUAN PUSTAKA", "7")
    add_p(doc,
          "Tinjauan pustaka disusun dari penelitian PMK yang memakai analisis spasial, "
          "machine learning, atau sistem informasi surveilans. Fokusnya adalah memetakan "
          "celah: model epidemiologi sudah banyak, sementara perangkat lunak SDSS operasional "
          "untuk pengambil keputusan di kabupaten masih jarang, apalagi yang menampilkan "
          "penjelasan model.")
    add_p(doc, "Tabel 7.1  Ringkasan penelitian terkait", bold=True, align="left",
          first_line=False, space_before=8, space_after=6)

    headers = ["No", "Peneliti (tahun)", "Inti metode", "Temuan yang relevan", "Celah bagi TA ini"]
    rows = [
        ["1", "Salman et al. (2025)", "KDE dan pemetaan bivariate QGIS; data iSIKHNAS Jawa Tengah",
         "Boyolali teridentifikasi sebagai titik awal wabah Mei 2022 dan kluster berisiko; densitas sapi berkorelasi dengan risiko",
         "Analisis spasial, belum menjadi SDSS web + XAI"],
        ["2", "Krisnawijaya et al. (2025)", "XGBoost, SMOTE, deteksi noise pada peternakan sapi perah Indonesia",
         "ML mampu mengklasifikasikan insidensi PMK pada data peternakan dengan infrastruktur veteriner terbatas",
         "Berhenti pada model, belum peta keputusan kabupaten"],
        ["3", "Punyapornwithaya et al. (2022)", "Perbandingan RF, XGBoost, SVM, regresi logistik",
         "Random Forest dan XGBoost memberi AUC tertinggi untuk klasifikasi wabah",
         "Belum diintegrasikan ke dashboard GIS daerah"],
        ["4", "Chen et al. (2020)", "Random Forest + peubah spasial dan iklim",
         "RF efektif memprediksi sebaran wabah dari data surveilans",
         "Konteks China; belum ada modul penjelasan untuk petugas lapangan"],
        ["5", "Alkhamis et al. (2025)", "Machine learning spasial yang interpretable",
         "Faktor lingkungan dan lanskap dapat menjelaskan kluster risiko PMK",
         "Fokus epidemiologi lanskap, bukan prototipe DSS kabupaten"],
        ["6", "Haoran et al. (2021)", "GIS-MCDA dan AHP untuk zonasi risiko",
         "Bobot kriteria (kepadatan ternak, rute) menghasilkan peta zonasi",
         "Berbasis pakar/AHP, belum klasifikasi ML + XAI"],
        ["7", "Kijazi et al. (2021)", "Sistem web-spasial + USSD/SMS pelaporan",
         "Pelaporan peternak mempercepat peta sebaran terverifikasi",
         "Monitoring, belum prediksi zona dan ranking vaksinasi"],
        ["8", "Li et al. (2024)", "SaTScan, Moran's I, klasifikasi peubah iklim",
         "Indikator bioklimat dan autokorelasi spasial penting sebagai prediktor",
         "Tidak merancang antarmuka keputusan"],
        ["9", "Moreno et al. (2023)", "Analisis jaringan transportasi ternak dan perankingan risiko",
         "Titik super-spreader dapat diubah menjadi prioritas SDSS",
         "Data lalu lintas ternak nasional sulit diperoleh untuk D3"],
        ["10", "González Gordon et al. (2022)", "Scoping review metode spasial PMK",
         "Banyak celah pada pemodelan yang tidak sampai ke keputusan operasional",
         "Review, bukan artefak perangkat lunak"],
        ["11", "Kapalaga et al. (2024)", "Random Forest terkalibrasi + SMOTE-ENN",
         "Kalibrasi probabilitas meningkatkan kualitas skor risiko",
         "Fokus metrik model, belum GIS operasional Boyolali"],
        ["12", "Gunasekera et al. (2026)", "Tinjauan alat epidemiologi PMK Asia Tenggara",
         "Alat spasial dan AI dipetakan menurut tahap pengendalian regional",
         "Kebijakan regional, bukan implementasi kabupaten"],
    ]
    make_table(doc, headers, rows, col_widths=[1.2, 3.2, 3.4, 4.0, 3.2])

    add_p(doc,
          "Posisi penelitian ini: mengisi celah antara peta/model PMK dan sistem yang dapat "
          "dipakai petugas, dengan tiga komponen dalam satu prototipe web, yaitu peta choropleth "
          "Boyolali, klasifikasi Random Forest tingkat kecamatan, dan penjelasan SHAP yang "
          "ditampilkan pada popup serta daftar prioritas vaksinasi. Penelitian Salman et al. (2025) "
          "menjadi rujukan kontekstual karena secara eksplisit menempatkan Boyolali pada dinamika "
          "wabah Jawa Tengah.",
          space_before=10)

    # ===== 8 RANCANGAN SISTEM =====
    add_heading_custom(doc, "RANCANGAN SISTEM (USULAN)", "8")
    add_p(doc, "8.1  Pengguna sistem", bold=True, align="left", first_line=False,
          space_before=8)
    add_p(doc,
          "Prototipe menyediakan dua peran. Petugas dinas masuk untuk memverifikasi laporan, "
          "melihat peta zona, membaca penjelasan model, dan mengekspor daftar prioritas "
          "kecamatan. Pelapor (peternak atau petugas lapang) mengirim laporan kasus (wilayah, "
          "tanggal, jumlah ternak terduga). Administrator mengelola akun dan memperbarui data "
          "master kecamatan.")

    add_p(doc, "8.2  Fitur utama", bold=True, align="left", first_line=False,
          space_before=8)
    fitur = [
        "Peta interaktif Kabupaten Boyolali dengan pewarnaan zona hijau–kuning–merah dan legenda.",
        "Popup kecamatan berisi status risiko, skor, jumlah laporan, dan ringkasan alasan prediksi.",
        "Formulir pelaporan kasus serta status verifikasi oleh petugas.",
        "Proses klasifikasi Random Forest yang menulis skor dan kelas risiko ke basis data.",
        "Panel Explainable AI (kontribusi fitur / SHAP) untuk kecamatan yang dipilih.",
        "Dashboard ranking prioritas vaksinasi atau surveilans berdasarkan skor risiko.",
    ]
    for t in fitur:
        add_p(doc, f"•  {t}", first_line=False, space_after=3)

    add_p(doc, "8.3  Arsitektur", bold=True, align="left", first_line=False,
          space_before=8)
    add_p(doc,
          "Antarmuka web (HTML/CSS/JavaScript dan Leaflet) memanggil API backend. Backend "
          "menyimpan pengguna, laporan, atribut kecamatan, dan hasil prediksi pada MySQL. "
          "Modul Python (scikit-learn dan SHAP) dilatih secara berkala atau dipicu setelah "
          "verifikasi laporan, lalu menulis ulang kelas risiko. Data batas wilayah memakai "
          "GeoJSON Boyolali yang sudah tersedia. PostGIS tidak diwajibkan pada prototipe D3 "
          "ini agar instalasi tetap sederhana; analisis spasial tingkat lanjut dapat ditambahkan "
          "kemudian bila diperlukan.")

    add_p(doc, "8.4  Peubah model (rencana)", bold=True, align="left", first_line=False,
          space_before=8)
    add_p(doc, "Tabel 8.1  Peubah kandidat model tingkat kecamatan", bold=True,
          align="left", first_line=False, space_after=6)
    make_table(
        doc,
        ["Peubah", "Keterangan", "Sumber rencana"],
        [
            ["Populasi sapi", "Jumlah atau kepadatan ternak", "BPS / dinas"],
            ["Riwayat kasus", "Jumlah kasus terverifikasi pada periode berjalan", "Dinas / iSIKHNAS / sintetis"],
            ["Cakupan vaksinasi", "Persentase atau status vaksin bila tersedia", "Dinas / asumsi literatur"],
            ["Curah hujan / musim", "Proksi iklim", "BMKG atau data cuaca terbuka"],
            ["Kedekatan zona merah", "Apakah berbatasan dengan kecamatan berisiko tinggi", "Dihitung dari peta"],
            ["Kelas risiko (label)", "Rendah / sedang / tinggi", "Aturan pakar + data kasus, atau label sintetis"],
        ],
        col_widths=[4.0, 6.0, 5.0],
        header_size=10,
        body_size=9,
    )

    add_p(doc, "8.5  Pembagian kerja", bold=True, align="left", first_line=False,
          space_before=10)
    add_p(doc, "Tabel 8.2  Pembagian tugas pelaksana", bold=True, align="left",
          first_line=False, space_after=6)
    make_table(
        doc,
        ["Pelaksana", "Fokus utama"],
        [
            ["Arrijal Azzam Rosyid",
             "Data spasial GeoJSON, peta Leaflet, choropleth, popup, antarmuka pelaporan, dan integrasi peta dengan API"],
            ["M. Naufal Arifki",
             "Basis data dan backend, pelatihan Random Forest, modul SHAP, ranking prioritas, autentikasi, dan pengujian model"],
            ["Bersama",
             "Analisis kebutuhan, pengujian black-box, UAT, serta penyusunan laporan dan presentasi sidang"],
        ],
        col_widths=[4.5, 10.5],
        header_size=10,
        body_size=9,
    )

    # ===== 9 METODE =====
    add_heading_custom(doc, "METODE PENELITIAN", "9")
    add_p(doc,
          "Metode mengikuti alur perancangan perangkat lunak yang diadaptasi dari Design Science "
          "Research secara ringkas: identifikasi masalah, perancangan artefak, implementasi "
          "prototipe, dan evaluasi. Siklus riset bertahun-tahun tidak digunakan.")
    langkah = [
        ("Studi literatur dan analisis kebutuhan",
         "Mengaji GIS kesehatan hewan, klasifikasi PMK, dan XAI; merumuskan kebutuhan petugas (peta zona, verifikasi, ranking)."),
        ("Pengumpulan dan praproses data",
         "Menyelaraskan GeoJSON kecamatan/desa dengan tabel atribut, menangani data kosong, dan menyusun label kelas risiko."),
        ("Perancangan basis data dan antarmuka",
         "Merancang skema MySQL, alur lapor–verifikasi–hitung ulang zona, serta wireframe peta dan dashboard."),
        ("Pelatihan model dan XAI",
         "Melatih Random Forest, menyeleksi peubah, menghitung metrik, dan menghasilkan penjelasan SHAP per kecamatan."),
        ("Implementasi prototipe SDSS",
         "Menggabungkan peta, API, model, dan panel rekomendasi dalam aplikasi web."),
        ("Pengujian dan evaluasi",
         "Black-box testing fitur, evaluasi model (akurasi, presisi, recall, F1-score), dan usability terbatas pada calon pengguna."),
    ]
    for i, (judul, isi) in enumerate(langkah, 1):
        p = add_p(doc, "", first_line=False, space_after=4)
        add_runs(p, [
            (f"{i}. {judul}. ", True, False, 12),
            (isi, False, False, 12),
        ])

    # ===== 10 JADWAL =====
    add_heading_custom(doc, "JADWAL KEGIATAN", "10")
    add_p(doc,
          "Kegiatan direncanakan selama enam bulan, Oktober 2026 sampai Maret 2027.",
          first_line=True)
    add_p(doc, "Tabel 10.1  Jadwal kegiatan", bold=True, align="left",
          first_line=False, space_after=6)

    # X = dikerjakan
    jadwal_rows = [
        ["Studi literatur", "X", "X", "", "", "", ""],
        ["Analisis kebutuhan dan pengumpulan data", "X", "X", "", "", "", ""],
        ["Praproses data dan pelabelan", "", "X", "X", "", "", ""],
        ["Perancangan UI/UX dan basis data", "", "X", "X", "", "", ""],
        ["Pengembangan prototipe peta dan backend", "", "", "X", "X", "", ""],
        ["Integrasi Random Forest dan SHAP", "", "", "", "X", "X", ""],
        ["Pengujian sistem dan UAT", "", "", "", "", "X", "X"],
        ["Penyusunan laporan", "", "", "X", "X", "X", "X"],
        ["Ujian pendadaran", "", "", "", "", "", "X"],
    ]
    make_table(
        doc,
        ["Kegiatan", "Okt", "Nov", "Des", "Jan", "Feb", "Mar"],
        jadwal_rows,
        col_widths=[7.5, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4],
        header_size=9,
        body_size=9,
    )

    # ===== 11 ANGGARAN =====
    add_heading_custom(doc, "ANGGARAN BIAYA", "11")
    add_p(doc, "Rencana biaya operasional Tugas Akhir adalah sebagai berikut.",
          first_line=True)
    add_p(doc, "Tabel 11.1  Rencana anggaran", bold=True, align="left",
          first_line=False, space_after=6)
    make_table(
        doc,
        ["No", "Uraian", "Jumlah (Rp)"],
        [
            ["1", "Hosting dan nama domain (opsional, jika prototipe dipublikasikan)", "750.000"],
            ["2", "Pengetikan, pencetakan, dan penjilidan laporan", "300.000"],
            ["3", "Dokumentasi", "50.000"],
            ["4", "Akses internet selama pengerjaan", "300.000"],
            ["5", "Koordinasi dan transportasi (apabila ada kunjungan dinas)", "150.000"],
            ["", "Total", "1.550.000"],
        ],
        col_widths=[1.5, 11.5, 3.0],
        header_size=10,
        body_size=10,
    )
    add_p(doc,
          "Pengembangan dan pengujian utama tetap dapat dilakukan secara lokal tanpa hosting. "
          "Pos hosting hanya dipakai jika prototipe perlu diakses pembimbing atau dinas secara daring.",
          space_before=8)

    # ===== DAFTAR PUSTAKA =====
    add_heading_custom(doc, "DAFTAR PUSTAKA", "12")
    pubs = [
        "Alkhamis, M. A., Abouelhassan, H., Alateeqi, A., Husain, A., Humphreys, J. M., Arzt, J., & Perez, A. M. (2025). Predicting the landscape epidemiology of foot-and-mouth disease in endemic regions: An interpretable machine learning approach. Viruses, 17(10), 1–20. https://doi.org/10.3390/v17101383",
        "Chen, J., Wang, J., Wang, M., Liang, R., Lu, Y., Zhang, Q., Chen, Q., & Niu, B. (2020). Retrospect and risk analysis of foot-and-mouth disease in China based on integrated surveillance and spatial analysis tools. Frontiers in Veterinary Science, 6, 1–13. https://doi.org/10.3389/fvets.2019.00511",
        "González Gordon, L., Porphyre, T., Muhanguzi, D., Muwonge, A., Boden, L., & Bronsvoort, B. M. d. C. (2022). A scoping review of foot-and-mouth disease risk, based on spatial and spatio-temporal analysis of outbreaks in endemic settings. Transboundary and Emerging Diseases, 69(6), 3198–3215. https://doi.org/10.1111/tbed.14769",
        "Gunasekera, U., Diep, N. T., Long, P. T., Chuong, V. D., Arzt, J., & Perez, A. (2026). An overview of epidemiological tools that support the progress of foot-and-mouth disease control in Southeast Asia. Pathogens, 15(9), 893. https://doi.org/10.3390/pathogens15090893",
        "Haoran, W., Jianhua, X., Maolin, O., Hongyan, G., Jia, B., Li, G., Xiang, G., & Hongbin, W. (2021). Assessment of foot-and-mouth disease risk areas in mainland China based on spatial multi-criteria decision analysis. BMC Veterinary Research, 17(1), 1–12. https://doi.org/10.1186/s12917-021-03084-5",
        "Kapalaga, G., Kivunike, F. N., Kerfua, S., Jjingo, D., Biryomumaisho, S., Rutaisire, J., Ssajjakambwe, P., Mugerwa, S., Abbey, S., Aaron, M. H., & Kiwala, Y. (2024). Enhancing random forest predictive performance for foot and mouth disease outbreaks in Uganda: A calibrated uncertainty prediction approach for varying distributions. Frontiers in Artificial Intelligence, 7, 1–26. https://doi.org/10.3389/frai.2024.1455331",
        "Kijazi, A., Kisangiri, M., Kaijage, S., & Shirima, G. (2021). A monitoring system for transboundary foot and mouth disease (FMD) considering the demographic characteristics in Gairo, Tanzania. Engineering, Technology and Applied Science Research, 11(4), 7302–7310. https://doi.org/10.48084/etasr.4140",
        "Krisnawijaya, N. N. K., Catal, C., Tekinerdogan, B., van der Tol, R., Hogeveen, H., & Herdiyeni, Y. (2025). A machine learning approach to identifying foot and mouth disease incidence in dairy farms with suboptimal veterinary infrastructure. Smart Agricultural Technology, 12, 101261. https://doi.org/10.1016/j.atech.2025.101261",
        "Li, Y., Qiu, S., Lu, H., & Niu, B. (2024). Spatio-temporal analysis and risk modeling of foot-and-mouth disease outbreaks in China. Preventive Veterinary Medicine, 224. https://doi.org/10.1016/j.prevetmed.2024.106120",
        "Moreno, F., Galvis, J., & Gómez, F. (2023). A foot and mouth disease ranking of risk using cattle transportation. PLoS ONE, 18(4), 1–15. https://doi.org/10.1371/journal.pone.0284180",
        "Punyapornwithaya, V., Klaharn, K., Arjkumpa, O., & Sansamur, C. (2022). Exploring the predictive capability of machine learning models in identifying foot and mouth disease outbreak occurrences in cattle farms in an endemic setting of Thailand. Preventive Veterinary Medicine, 207, 105706. https://doi.org/10.1016/j.prevetmed.2022.105706",
        "Salman, A., Susetya, H., Indarjulianto, S., & Budiyanto, A. (2025). Spatiotemporal analysis of the re-emerging foot and mouth disease outbreak in Central Java, Indonesia. Open Veterinary Journal, 15(6), 2703–2714. https://doi.org/10.5455/OVJ.2025.v15.i6.39",
    ]
    for ref in pubs:
        p = add_p(doc, ref, first_line=False, space_after=8, align="justify")
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-1.0)

    add_p(doc,
          "Catatan: Daftar di atas adalah rujukan inti yang dipakai pada naskah. Rujukan tambahan "
          "dari draf sebelumnya dapat dimasukkan kembali pada laporan akhir apabila sitasi dipakai "
          "di bab pembahasan.",
          italic=True, first_line=False, space_before=8)

    doc.save(OUT)
    print("SAVED", OUT)


if __name__ == "__main__":
    main()
