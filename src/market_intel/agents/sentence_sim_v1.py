from sentence_transformers import SentenceTransformer
import numpy as np
import torch

class SentenceSimilarityModelSmall:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def encode_sentence(self, text: str, convert_to_tensor: bool = False) -> np.ndarray:
        return self.model.encode(text, convert_to_tensor=convert_to_tensor)

    def get_similarities(self, text1: np.ndarray, text2: np.ndarray) -> float:
        return self.model.similarity(text1, text2).item()