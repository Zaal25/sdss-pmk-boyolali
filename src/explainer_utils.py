"""Callable picklable untuk SHAP KernelExplainer (Tahap 2 - XAI)."""


class PipelinePredictor:
    """
    Membungkus pipeline scikit-learn menjadi fungsi predict_proba yang bisa
    di-pickle. Ditempatkan di modul tersendiri supaya joblib.load dari modul
    lain (mis. models.predict) tidak gagal mencari kelas __main__.
    """

    def __init__(self, pipeline):
        self.pipeline = pipeline

    def __call__(self, X_raw):
        return self.pipeline.predict_proba(X_raw)
