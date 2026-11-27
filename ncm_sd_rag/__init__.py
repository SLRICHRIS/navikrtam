"""navīkṛtam, the NCM + SD-RAG one-million-parameter source selector."""
from .selector import MODEL_ID, MODEL_NAME, WEIGHTS_SHA256, Selector

__version__ = "0.1.2"
__all__ = ["MODEL_ID", "MODEL_NAME", "WEIGHTS_SHA256", "Selector", "__version__"]
