import hashlib

def create_text_hash(text: str) -> str:
    normalized_text = " ".join(text.lower().split())
    return hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()