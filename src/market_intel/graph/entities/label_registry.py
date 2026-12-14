class EntityLabelRegistry:
    def __init__(self):
        self.ENTITY_LABEL_MAP = {
            # Organizations
            "company": "Organization",
            "subsidiary": "Organization",
            "financial_institution": "Organization",
            "government_agency": "Organization",
            "regulatory_body": "Organization",
            "central_bank": "Organization",
            "stock_exchange": "Organization",
            "brokerage_firm": "Organization",
            "credit_rating_agency": "Organization",
            "investment_fund": "Organization",

            # People
            "person": "Person",
            "executive": "Person",
            "analyst": "Person",
            "government_official": "Person",

            # Market entities
            "stock": "Stock",
            "stock_ticker": "Stock",
            "market_index": "MarketIndex",
            "financial_instrument": "FinancialInstrument",
            "derivative": "FinancialInstrument",
            "bond": "FinancialInstrument",
            "commodity": "Commodity",
            "currency": "Currency",
            "cryptocurrency": "Cryptocurrency",

            # Economic and financial concepts
            "economic_indicator": "EconomicIndicator",
            "industry_sector": "Sector",

            # Geographical entities
            "country": "Geography",
            "geographic_location": "Geography",
        }

    def get_neo4j_label(self, entity_type: str) -> str:
        """
        Resolve an NLP entity type to its Neo4j label.
        """

        normalized_type = entity_type.strip().lower()
        label = self.ENTITY_LABEL_MAP.get(normalized_type)
        if label is None:
            raise ValueError(f"Unsupported entity type: {entity_type}")

        return label

    def is_supported_entity_type(self, entity_type: str) -> bool:
        return entity_type.strip().lower() in self.ENTITY_LABEL_MAP

    def get_supported_entity_types(self) -> list[str]:
        return list(self.ENTITY_LABEL_MAP.keys())

    def get_neo4j_labels(self) -> list[str]:
        return sorted(set(self.ENTITY_LABEL_MAP.values()))
