import yaml
from sentence_transformers import util
import torch

from src.market_intel.utils.load_taxonomy import load_taxonomy_as_dict
from src.market_intel.agents.sentence_sim_v1 import SentenceSimilarityModelSmall

class PolarityAwareEventMapper:
    def __init__(self, event_taxonomy_fp: str = "event_types.yaml", model: SentenceSimilarityModelSmall = None):
        self.event_taxonomy = load_taxonomy_as_dict(event_taxonomy_fp)
        self.events = []
        self.event_to_category = {}
        
        for category, event_list in self.event_taxonomy.get("event_types", {}).items():
            if event_list:
                for event in event_list:
                    self.events.append(event)
                    self.event_to_category[event] = category
                    
        self.formatted_events = [e.replace("_", " ") for e in self.events]
        
        print("Loading embedding model...")
        self.model = model
        self.event_embeddings = self.model.encode_sentence(self.formatted_events, convert_to_tensor=True)
        print("Ready!")

    def _get_polarity(self, event: str) -> str:
        """Categorizes an event by its directional polarity."""
        positive_keywords = [
            "surge", "increase", "growth", "raised", "up", "beat", "upgrade", 
            "approval", "completed", "inflow", "rally", "higher", "positive"
        ]
        negative_keywords = [
            "decline", "drop", "miss", "lowered", "down", "cut", "downgrade", 
            "rejection", "loss", "default", "outflow", "selloff", "shutdown", 
            "closure", "cancellation", "investigation", "penalty", "crisis"
        ]
        
        event_lower = event.lower()
        
        has_pos = any(kw in event_lower for kw in positive_keywords)
        has_neg = any(kw in event_lower for kw in negative_keywords)
        
        if has_pos and not has_neg:
            return "positive"
        if has_neg and not has_pos:
            return "negative"
        return "neutral"

    def get_similar_events(self, target_event: str, top_k: int = 5, score_threshold: float = 0.4, strict_polarity: bool = True) -> list:
        """
        Returns semantically similar events while optionally filtering out 
        direct opposites (polar opposites).
        """
        if target_event not in self.events:
            raise ValueError(f"Event '{target_event}' not found in taxonomy.")
            
        target_idx = self.events.index(target_event)
        target_embedding = self.event_embeddings[target_idx]
        target_polarity = self._get_polarity(target_event)
        
        cos_scores = util.cos_sim(target_embedding, self.event_embeddings)[0]
        top_results = torch.topk(cos_scores, k=len(self.events))
        
        similar_list = []
        for score, idx in zip(top_results.values, top_results.indices):
            idx = idx.item()
            event_name = self.events[idx]
            score_val = score.item()
            
            if event_name == target_event or score_val < score_threshold:
                continue
                
            # Polarity enforcement: If strict, prevent positive vs negative matches
            if strict_polarity and target_polarity != "neutral":
                event_polarity = self._get_polarity(event_name)
                if event_polarity != "neutral" and event_polarity != target_polarity:
                    # Skip direct opposites (e.g., surge vs decline)
                    continue
                    
            similar_list.append({
                "event": event_name,
                "category": self.event_to_category[event_name],
                "similarity_score": round(score_val, 3)
            })
            
            if len(similar_list) >= top_k:
                break
                
        return similar_list

# if __name__ == "__main__":
#     sim_agent = SentenceSimilarityModelSmall()
#     mapper = PolarityAwareEventMapper(model=sim_agent)
#     evt_type = "regulatory_policy_change"
#     print(f"Similar to {evt_type} (Polarity Aware):")
#     for match in mapper.get_similar_events(evt_type, top_k=5, strict_polarity=True):
#         print(f"- {match['event']} (Score: {match['similarity_score']})")