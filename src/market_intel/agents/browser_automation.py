import time
import yaml
import asyncio
from pathlib import Path
import random
# from playwright.sync_api import sync_playwright
from playwright.async_api import async_playwright


from src.market_intel.nlp.prompts.entity_event_relationship_prompt import ENTITY_EVENT_RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT
from src.market_intel.utils.load_taxonomy import load_taxonomy

class BrowserAgentEngine:

    def __init__(self, user_data_dir="./browser_profile", headless=False):
        # Persistent user data directory saves your login session/cookies
        self.user_data_dir = user_data_dir
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.page = None

        self._request_lock = asyncio.Lock()
        self._started = False

    async def start(self):
        """Start one persistent browser session."""

        if self._started:
            return

        self.playwright = await async_playwright().start()

        self.browser = await self.playwright.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            headless=self.headless,
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
            ],
        )

        pages = self.browser.pages
        self.page = pages[0] if pages else await self.browser.new_page()

        self._started = True

    async def close(self):
        """Close browser and Playwright resources."""

        try:
            if self.browser:
                await self.browser.close()
        finally:
            self.browser = None
            self.page = None
            self._started = False

            if self.playwright:
                await self.playwright.stop()
                self.playwright = None

    async def _ensure_authenticated(self, chat_input_selector: str, login_timeout: int = 180000):
        """
        Detects if the page redirected to a login screen and pauses 
        so you can log in manually on the first run.
        """
        page = self.page
        await asyncio.sleep(2)  # Allow any initial JS redirects to settle

        # Check URL or common login elements (password field / sign-in keywords)
        is_login_url = any(k in page.url.lower() for k in ["login", "sign_in", "signin", "auth"])
        has_password_field = await page.locator("input[type='password']").count() > 0

        if is_login_url or has_password_field:
            if self.headless:
                raise RuntimeError(
                    "Session is not logged in, and headless=True prevents manual login. "
                    "Run once with headless=False to log in and save the session."
                )

            print("\n" + "=" * 60)
            print("ACTION REQUIRED: Login screen detected!")
            print("Please log in manually in the open browser window.")
            print("Waiting up to 3 minutes for the chat interface to load...")
            print("=" * 60 + "\n")

            # Wait until we leave the login URL AND the actual chat box appears
            await page.wait_for_function(
                """() => {
                    const url = window.location.href.toLowerCase();
                    return !url.includes('login') && !url.includes('sign_in') && !url.includes('signin');
                }""",
                timeout=login_timeout,
            )
            await page.locator(chat_input_selector).wait_for(state="visible", timeout=30000)
            print("Login successful! Session cookies saved to profile.\n")
            await asyncio.sleep(random.uniform(1.5, 2.5))

    async def _wait_for_stable_response(
        self,
        response_selector: str,
        timeout: int = 60000,
        stable_checks: int = 6,
        poll_interval: float = 0.5,
        stop_selector: str = None,
    ):
        """
        Wait for response text to stabilize.

        If stop_selector is supplied, also verify that
        the generation control is no longer visible.
        """

        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout / 1000

        previous_text = ""
        stable_count = 0

        while loop.time() < deadline:

            responses = await self.page.locator(
                response_selector
            ).all_inner_texts()

            current_text = responses[-1].strip() if responses else ""

            if current_text and current_text == previous_text:
                stable_count += 1
            else:
                stable_count = 0

            previous_text = current_text

            generation_finished = True

            if stop_selector:
                generation_finished = not await self.page.locator(
                    stop_selector
                ).is_visible()

            if (
                current_text
                and stable_count >= stable_checks
                and generation_finished
            ):
                return current_text

            await asyncio.sleep(poll_interval)

        raise TimeoutError(
            "Response generation did not complete within the timeout."
        )

    # async def query_chat(
    #     self, url: str, prompt: str, input_selector: str, response_selector: str, web_search_toggle_selector: str = None, stop_selector: str = None
    # ):
    #     async with async_playwright() as p:
    #         # Launch browser with a persistent context (keeps you logged in)

    #         browser = await p.chromium.launch_persistent_context(
    #             user_data_dir=self.user_data_dir,
    #             headless=self.headless,
    #             user_agent=(
    #                 "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML,"
    #                 " like Gecko) Chrome/124.0.0.0 Safari/537.36"
    #             ),
    #             viewport={"width": 1280, "height": 800},
    #             args=[
    #                 "--disable-blink-features=AutomationControlled",
    #                 "--disable-infobars",
    #                 "--disable-background-timer-throttling",
    #                 "--disable-renderer-backgrounding",
    #                 "--disable-backgrounding-occluded-windows",
    #             ],
    #         )

    #         page = await browser.new_page()
    #         print(f"Navigating to {url}...")
    #         await page.goto(url, wait_until="domcontentloaded", timeout=60000)

    #         print("Waiting for chat input box...")
    #         await page.wait_for_selector(input_selector, timeout=60000)

    #         # Disabling the web search
    #         try:
    #             search_toggle = page.locator("div.ds-toggle-button").filter(
    #                 has=page.locator("span", has_text="Search")
    #             )
    #             if await search_toggle.count() > 0:
    #                 is_active = await search_toggle.get_attribute("aria-pressed")
    #                 if is_active == "true":
    #                     print("Disabling web search...")
    #                     await search_toggle.click()
    #                     await asyncio.sleep(0.5)
    #         except Exception as e:
    #             print(f"Warning: Could not find or click web search toggle: {e}")

    #         # Type the prompt into the chat box
    #         print("Typing prompt...")
    #         await page.click(input_selector)
    #         await page.fill(input_selector, prompt)

    #         # Submit the prompt (press Enter)
    #         await page.press(input_selector, "Enter")

    #         print("Waiting for response generation to complete...")
    #         # Allow a brief buffer for streaming to start
    #         await asyncio.sleep(3)

    #         # Wait until the response stream settles (monitoring element count or change)
    #         # Note: AI interfaces stream tokens, so we wait for stable text length
    #         previous_text = ""
    #         stable_count = 0

    #         while stable_count < 5:  # Check if text stops changing for ~2.5 seconds
    #             responses = await page.locator(response_selector).all_inner_texts()
    #             if responses:
    #                 current_text = responses[-1]
    #                 if current_text == previous_text:
    #                     stable_count += 1
    #                 else:
    #                     previous_text = current_text
    #                     stable_count = 0
    #             await asyncio.sleep(0.5)

    #         print("Response captured successfully!")
    #         await browser.close()
    #         return previous_text

    async def query_chat(
        self,
        url: str,
        prompt: str,
        input_selector: str,
        response_selector: str,
        web_search_toggle_selector: str = None,
        stop_selector: str = None,
    ):

        async with self._request_lock:

            if not self._started:
                raise RuntimeError("BrowserAgentEngine is not started.")

            page = self.page

            try:
                if page.url != url:
                    await page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=60000,
                    )
                    # Check if we landed on the login page before touching anything
                    await self._ensure_authenticated(chat_input_selector=input_selector)

                input_box = page.locator(input_selector)
                await input_box.wait_for(
                    state="visible",
                    timeout=30000,
                )

                # Natural mouse movement toward the input area
                box = await input_box.bounding_box()
                if box:
                    target_x = box["x"] + box["width"] / 2 + random.randint(-20, 20)
                    target_y = box["y"] + box["height"] / 2 + random.randint(-5, 5)
                    await page.mouse.move(target_x, target_y, steps=random.randint(8, 15))

                await asyncio.sleep(random.uniform(0.3, 0.7))

                # Optional search toggle handling
                if web_search_toggle_selector:
                    toggle = page.locator(web_search_toggle_selector)
                    if await toggle.count() > 0:
                        if await toggle.get_attribute("aria-pressed") == "true":
                            # Move mouse to toggle before clicking
                            t_box = await toggle.bounding_box()
                            if t_box:
                                await page.mouse.move(
                                    t_box["x"] + t_box["width"] / 2,
                                    t_box["y"] + t_box["height"] / 2,
                                    steps=random.randint(5, 10)
                                    )
                            await asyncio.sleep(random.uniform(0.2, 0.5))
                            await toggle.click()
                            await asyncio.sleep(random.uniform(0.4, 0.8))

                # Click input box to focus
                await input_box.click()
                await asyncio.sleep(random.uniform(0.4, 0.9))

                # # Human-like typing with randomized keystroke delays
                # print("Typing prompt with human behavioral cadence...")
                # for char in prompt:
                #     await page.keyboard.type(char, delay=random.randint(50, 160))
                #     # Occasionally introduce a tiny cognitive pause (typo correction / reading effect)
                #     if char in ['.', ',', '?', '\n'] and random.random() < 0.3:
                #         await asyncio.sleep(random.uniform(0.2, 0.5))

                # # 3. Short pause before hitting enter (mimicking reading/reviewing prompt)
                await input_box.fill(prompt)
                await asyncio.sleep(random.uniform(0.8, 1.8))
                await input_box.press("Enter")

                # Wait for response
                response = await self._wait_for_stable_response(
                    response_selector=response_selector,
                    timeout=60000,
                    stop_selector=stop_selector,
                )

                # Basic access-restriction check
                restriction_terms = [
                    "unusual activity",
                    "temporarily suspended",
                    "access denied",
                ]

                if any(
                    term in response.lower()
                    for term in restriction_terms
                ):
                    raise RuntimeError(
                        "Access restriction detected. "
                        "Stopping further requests."
                    )

                return response

            except Exception:
                # Preserve the browser session for inspection.
                # Do not automatically resubmit the prompt.
                raise


# --- Example Execution ---
# if __name__ == "__main__":

#     async def main() -> None:

#       system_prompt = ENTITY_EVENT_RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT

#       engine = BrowserAgentEngine(headless=True)  # Set to True to run invisibly

#       # Example using Mistral Chat (Adjust selectors if their frontend layout shifts)
#       # Tip: Run headless=False first to log in manually on the browser instance that opens.
#       chat_url = "https://chat.deepseek.com/"
#       #   user_prompt = "Extract financial terms from: Apple Inc reported $90B revenue."
#       user_prompt = """
#       Cabinet approves ₹10,000 crore push to expand container manufacturing
#       """
#       entity_yaml = load_taxonomy("entity_types.yaml")
#       event_yaml = load_taxonomy("event_types.yaml")
#       relationship_yaml = load_taxonomy("relationship_types.yaml")

#       augmented_prompt = system_prompt.replace("{{ENTITY_TYPES_YAML}}", entity_yaml).replace("{{EVENT_TYPES_YAML}}", event_yaml).replace("{{RELATIONSHIP_TYPES_YAML}}", relationship_yaml).replace("{{ARTICLE_CONTENT}}", user_prompt)

#       # print(augmented_prompt)
#       # Generic placeholders for typical chat app textareas and message bubbles
#       # (Inspect element on the target page if these need minor CSS tweaks)
#       input_box = "textarea, div[contenteditable='true'], input[type='text']"
#       message_bubbles = (  # Target container for the message text stream
#           "div.message-content, div[class*='message']"
#       )

#       print("Starting browser automation run...")
#       result = await engine.query_chat(chat_url, augmented_prompt, input_box, message_bubbles)
#       print("\n--- Agent Final Output ---\n", result)

#     asyncio.run(main())


#### RUN THIS BELOW PART ONCE TO MANUALLY LOG IN ONCE. THEN AGAIN COMMMENT THIS OUT
if __name__ == "__main__":

    async def main() -> None:

        system_prompt = ENTITY_EVENT_RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT

        engine = BrowserAgentEngine(headless=False)  # Set to True to run invisibly

        # Example using Mistral Chat (Adjust selectors if their frontend layout shifts)
        # Tip: Run headless=False first to log in manually on the browser instance that opens.
        chat_url = "https://chat.deepseek.com/"
        #   user_prompt = "Extract financial terms from: Apple Inc reported $90B revenue."
        user_prompt = """
      RateGain Travel Technologies Limited has announced that it has secured a rupee term loan facility of up to ₹340 crore from HDFC Bank Limited. The facility agreement was executed on December 3, 2026, and the funds are intended for on-lending to RateGain Technologies Limited, UK, a wholly-owned subsidiary of the company. In connection with this loan facility, several wholly-owned subsidiaries of RateGain Travel have provided corporate guarantees. These subsidiaries include RateGain Technologies Inc., RateGain Adara Inc., and Sojern, Inc., alongside RateGain Technologies Limited, UK. The guarantees have been issued in favour of Catalyst Trusteeship Limited, which acts as the Security Trustee for the benefit of the lenders, with HDFC Bank Limited positioned as the Lenders’ Agent.According to the company, the promoter or promoter group does not have any interest in this transaction as the guarantees are provided by its wholly-owned subsidiaries. RateGain Travel Technologies Limited has stated that no adverse impact is foreseen as a result of these guarantees, as they are intended to secure the facility availed by the company. This development follows earlier disclosures made by RateGain on November 30, 2026, and December 4, 2026, pursuant to Regulation 30 read with Schedule III of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015. For further details, the company has attached a disclosure as Annexure-A, outlining the specifics required under the relevant regulations. The shares of RateGain Travel Technologies Limited are listed on the National Stock Exchange of India Limited under the ticker 'RATEGAIN' and on BSE Limited with the code '543417'.
      """
        entity_yaml = load_taxonomy("entity_types.yaml")
        event_yaml = load_taxonomy("event_types.yaml")
        relationship_yaml = load_taxonomy("relationship_types.yaml")

        augmented_prompt = (
            system_prompt.replace("{{ENTITY_TYPES_YAML}}", entity_yaml)
            .replace("{{EVENT_TYPES_YAML}}", event_yaml)
            .replace("{{RELATIONSHIP_TYPES_YAML}}", relationship_yaml)
            .replace("{{ARTICLE_CONTENT}}", user_prompt)
        )

        # print(augmented_prompt)
        # Generic placeholders for typical chat app textareas and message bubbles
        # (Inspect element on the target page if these need minor CSS tweaks)
        input_box = "textarea, div[contenteditable='true'], input[type='text']"
        message_bubbles = (  # Target container for the message text stream
            "div.message-content, div[class*='message']"
        )
        web_search_toggle_box = 'div.ds-toggle-button:has(span:text-is("Search"))'

        try:

            print("Starting browser automation run...")
            await engine.start()
            result = await engine.query_chat(
                chat_url,
                augmented_prompt,
                input_box,
                message_bubbles,
                web_search_toggle_box,
            )
            print("\n--- Agent Final Output ---\n", result)

        finally:
            await engine.close()

    asyncio.run(main())
