"""Heuristic metadata extraction (venue / models / datasets) from paper text."""

import re

VENUES = [
    "NeurIPS", "NIPS", "ICLR", "ICML", "AAAI", "IJCAI", "KDD", "SIGIR", "WWW",
    "CVPR", "ICCV", "ECCV", "IEEE", "ACM", "arXiv", "Elsevier", "Springer",
    "TKDE", "TNNLS", "CIKM", "WSDM", "VLDB", "AAAI",
]

MODELS = [
    "Informer", "Autoformer", "PatchTST", "DLinear", "FEDformer", "TimesNet",
    "Crossformer", "SCINet", "iTransformer", "PatchMixer", "N-BEATS", "NBEATS",
    "Graph WaveNet", "ASTGCN", "STGCN", "TCN", "GCN", "GAT", "LSTM", "GRU",
    "RNN", "CNN", "MLP", "TFT", "DeepAR", "Transformer", "ARIMA", "Prophet",
]

DATASETS = [
    "ETTh1", "ETTh2", "ETTm1", "ETTm2", "Electricity", "Traffic", "Weather",
    "ILI", "Exchange", "METR-LA", "PEMS03", "PEMS04", "PEMS08", "PEMS",
    "Solar", "SZ-Taxi", "SelfRegulationSCP1", "SelfRegulationSCP2", "UCR",
]


def _find_keywords(text: str, keywords: list[str]) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for keyword in keywords:
        pattern = r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])"
        if re.search(pattern, text, re.IGNORECASE):
            found.append(keyword)
    return found


def extract_metadata(text: str) -> dict:
    return {
        "venues": _find_keywords(text[:8000], VENUES),
        "models": _find_keywords(text, MODELS),
        "datasets": _find_keywords(text, DATASETS),
    }
