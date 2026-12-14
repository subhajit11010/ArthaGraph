import asyncio
import os
import uuid
import time

import httpx
from pydantic import BaseModel
from typing import Any

from src.market_intel.nlp.schema import RawEntitySchema, RawEventSchema

# Set these in your shell / .env instead of hardcoding:
#   export COLAB_URL="https://xxxx.ngrok-free.app"   (changes every time the Colab cell restarts)
#   export COLAB_API_SECRET="..."
COLAB_URL = os.environ.get("COLAB_URL")
API_SECRET = os.environ.get("COLAB_API_SECRET", "subha001")


class ExtractionResult(BaseModel):
    entities: list[RawEntitySchema]
    events: list[RawEventSchema]


SCHEMA_DICT = ExtractionResult.model_json_schema()


class ColabSLMEngine:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        max_in_flight: int = 1,
        poll_interval: float = 2.0,
        job_timeout: float = 300.0,
    ):
        if not api_key:
            raise ValueError("COLAB_API_SECRET is not set")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.poll_interval = poll_interval
        self.job_timeout = job_timeout
        self._sem = asyncio.Semaphore(max_in_flight)
        self._headers = {
            "X-API-Key": self.api_key,
            # skips ngrok's free-tier interstitial page
            "ngrok-skip-browser-warning": "true",
        }
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=15.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

    async def extract_article(self, article_id: str, article_text: str, schema_dict: dict[str, Any]) -> dict:
        # Unique job id so a re-run of the same article never reads a stale "done" result
        job_id = f"{article_id}-{uuid.uuid4().hex[:8]}"
        payload = {
            "article_id": job_id,
            "article_text": article_text,
            "json_schema": schema_dict,
        }

        async with self._sem:
            try:
                submit = await self._client.post(
                    f"{self.base_url}/extract", json=payload, headers=self._headers
                )
                submit.raise_for_status()

                loop = asyncio.get_running_loop()
                deadline = loop.time() + self.job_timeout

                while loop.time() < deadline:
                    await asyncio.sleep(self.poll_interval)
                    try:
                        poll = await self._client.get(
                            f"{self.base_url}/result/{job_id}", headers=self._headers
                        )
                        poll.raise_for_status()
                    except (httpx.TransportError, httpx.HTTPStatusError):
                        continue  # transient tunnel hiccup, keep polling until deadline
                    state = poll.json()

                    status = state.get("status")
                    if status == "done":
                        parsed = ExtractionResult.model_validate_json(state["output"])
                        return {
                            "article_id": article_id,
                            "data": parsed.model_dump(),
                            "prompt_eval_count": state.get("prompt_eval_count"),
                            "eval_count": state.get("eval_count"),
                        }
                    if status == "error":
                        return {
                            "article_id": article_id,
                            "error": f"Colab worker error: {state.get('error')}",
                            "raw_output": (state.get("output") or "")[:2000],
                        }

                return {"article_id": article_id, "error": "Timed out waiting for result"}

            except Exception as e:
                return {"article_id": article_id, "error": f"{type(e).__name__}: {e!r}"}

    async def close(self):
        await self._client.aclose()


async def run_pipeline(articles: list[tuple[str, str]]):
    engine = ColabSLMEngine(COLAB_URL, API_SECRET, max_in_flight=2)
    try:
        tasks = [
            asyncio.create_task(engine.extract_article(aid, text, schema_dict=SCHEMA_DICT))
            for aid, text in articles
        ]
        for coro in asyncio.as_completed(tasks):
            result = await coro
            if "error" in result:
                print(f"[ERROR] {result['article_id']}: {result['error']}")
            else:
                print(
                    f"[OK] {result['article_id']} | prompt_eval={result.get('prompt_eval_count')} "
                    f"| data={result['data']}"
                )
                # save result["data"] to your SQLite EntityDatabase / EventDatabase here
    finally:
        await engine.close()


if __name__ == "__main__":
    sample_articles = [
        ("art_001", """
            PRISM (Oravel Stays Limited) plans to raise up to ₹33,500 million (₹3,350 crore) through a fresh issue of equity shares as part of its upcoming initial public offering (IPO), which opens for subscription on December 11, 2026.

The company intends to utilise the net proceeds from the fresh issue towards investment in its subsidiary, Oravel Stays Singapore Pte. Ltd., for repayment or prepayment, either partially or fully, of certain borrowings, besides meeting general corporate purposes.

The IPO price band has been fixed at ₹12 to ₹13 per equity share, with a face value of ₹1 each. The issue will close on December 15, 2026, while the anchor investor bidding will take place on December 10, 2026.

Investors can bid for a minimum of 1,153 equity shares and in multiples of 1,153 shares thereafter.

The equity shares are proposed to be listed on NSE and BSE, with NSE acting as the designated stock exchange. The issue is being managed by eight book-running lead managers, including Axis Capital, Citigroup Global Markets India, Goldman Sachs (India) Securities, ICICI Securities, InCred Capital Financial Services, Intensive Fiscal Services, JM Financial and SBI Capital Markets.
        """),

        ("art_002", """
                    Embassy Developments Limited has announced plans to achieve a Gross Development Value (GDV) of ₹2,000 crore through its upcoming 18-acre premium residential project in the sought-after location of Whitefield, Bengaluru. This project is being developed in Bhodanahosahalli, near Samethanahalli Road, and is expected to comprise approximately 956 residential units.

Scheduled for launch in March 2027, the development will feature six towers with around 1.7 million square feet of saleable area, offering a mix of 2, 3, and 3.5 BHK residences. It aims to cater to a modern lifestyle with spacious residences, privacy, community amenities, and an emphasis on nature-friendly living environments. This makes it particularly appealing for technology professionals and young families looking to upgrade their homes while staying connected to the city’s eastern employment hubs.

What distinguishes this project is its rare natural surroundings—over 70% of the area will remain open space, and it will be adjacent to the 24-acre Bhodanahosahalli Lake. This unique proposition is increasingly rare in densely developed urban neighbourhoods.

Whitefield remains a compelling market due to its well-established employment ecosystems and robust social infrastructure, further enhanced by its connectivity, including the operational Purple Line of Namma Metro. The area’s development scope supports attractive propositions for potential homeowners seeking to benefit from both nature and urban conveniences.

Embassy Developments Limited, with its strong presence in North Bengaluru, is now focusing on East Bengaluru. This follows the successful sell-out of Embassy East Avenue in Whitefield, demonstrating the company's strategy of deepening its presence in Bengaluru’s most promising residential micro-markets.

About Embassy Developments, formerly Equinox India Developments Limited, it is a major listed real estate developer in India, specialising in a wide array of residential and commercial projects across key urban centres, including Bengaluru and the Mumbai Metropolitan Region (MMR), among others. The company stands to benefit from its promoter, the Embassy Group, known for its extensive track record over three decades and over 100 million sq. ft. of developed space.

For further details regarding the project or additional queries, interested parties can contact Arjun Choudhury [Arjun.c@embassyindia.com] or Sera Minocher [sera.r@embassyindia.com].
                """)
    ]

    start_time = time.time()
    asyncio.run(run_pipeline(sample_articles))
    end_time = time.time()

    print(f"Finished in {end_time - start_time} seconds.")