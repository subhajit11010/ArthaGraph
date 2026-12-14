from langdetect import detect, DetectorFactory
from langdetect.lang_detect_exception import LangDetectException

DetectorFactory.seed = 0


class LangDetector:
    def __init__(self):
        return
    
    def detect_language(self, text: str | None) -> str | None:
        """
        Detect the language of a text.

        Returns:
            ISO 639-1 language code (e.g., 'en', 'hi') or None
            if the text is empty or language detection fails.
        """
        if not text or not text.strip():
            return None

        try:
            return detect(text.strip())
        except LangDetectException:
            return None


if __name__ == '__main__':
    lang_engine = LangDetector()
    text = "अगर आज दोपहर आपके पास समय हो, तो क्या आप मेरी चाबियाँ ढूंढने में मदद कर सकते हैं क्योंकि मुझे याद नहीं आ रहा है कि मैंने उन्हें कहाँ रखा था?"
    la = lang_engine.detect_language(text=text)
    print(la)