import asyncio
import re
from urllib.parse import urlsplit, urlunsplit, quote, unquote
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from src.market_intel.news.schema import IngestedItem, NormalizedItem

# Regex to find percent-encoded octets (e.g., %2f, %3A)
PERCENT_ENC_RE = re.compile(r'%[0-9a-fA-F]{2}')
# Characters that should never remain percent-encoded per RFC 3986 (ALPHA, DIGIT, '-', '.', '_', '~')
UNRESERVED_CHARS = set(b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")

class NormalizationEngine:
    def __init__(self):
        pass

    def decode_match(self, match: re.Match) -> str:
        """Decodes percent-encoded octets if they represent unreserved characters.
        Otherwise, normalizes the hex characters to uppercase."""
        hex_str = match.group(0)
        byte_val = int(hex_str[1:], 16)
        
        if byte_val in UNRESERVED_CHARS:
            return chr(byte_val)
        return hex_str.upper()

    def normalize_url(self, url: str) -> str:
        """Strictly safe URL normalization according to RFC 3986.
        Preserves all query parameters, fragments, and paths while resolving 
        syntax variance."""
        if not url:
            # raise Exception(" [Normalization failed] The URL should not be empty..")
            return ""
        
        parsed = urlsplit(url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
        port = parsed.port
        path = parsed.path
        
        # Normalize host and strip default ports (RFC 3986 Section 6.2.3)
        host = host.lower()
        if port:
            if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
                pass # Strip standard ports
            else:
                host = f"{host}:{port}"

        # Handle empty paths safely
        if not path and scheme in ("http", "https"):
            path = "/"

        # Remove dot-segments (. and .. relative paths) safely (RFC 3986 Section 5.2.4)
        # urlsplit/urlunsplit handles basic relative paths, but we ensure structure is preserved
        if ".." in path or "/./" in path:
            segments = []
            for segment in path.split("/"):
                if segment == ".":
                    continue
                elif segment == "..":
                    if segments and segments[-1] != "..":
                        segments.pop()
                else:
                    segments.append(segment)
            path = "/".join(segments)
            if not path.startswith("/") and parsed.path.startswith("/"):
                path = "/" + path

        # Normalize Percent-Encoding (RFC 3986 Section 6.2.2.1)
        # Decode unreserved bytes and uppercase the rest of the hex sequences
        path = PERCENT_ENC_RE.sub(self.decode_match, path)
        
        # Reconstruct without altering structural query or fragment content
        return urlunsplit((
            scheme,
            host,
            path,
            parsed.query,
            parsed.fragment
        ))

    def normalize_datetime(self, dt: datetime) -> datetime:
        return dt.replace(tzinfo = timezone.utc)

    def parse_html(self, html_text: str) -> str:
        """
            Parses financial HTML content into a clean, human-readable text format,
            preserving structural separation for lists and paragraphs.
        """
        if not html_text:
            return ""
        
        
        soup = BeautifulSoup(html_text, "html.parser")
        lines = []
                
        for element in soup.find_all(["li", "p"]):
            # 1. Use an explicit space separator to keep words apart across tags
            # 2. Extract text fragments safely
            text = element.get_text(separator=" ", strip=True)
            
            if not text:
                continue
                
            # Clean up multi-spaces generated inside the block string conversion
            cleaned_block = re.sub(r'\s+', ' ', text)
            
            # Format bullet list structures clearly
            if element.name == "li":
                lines.append(f"- {cleaned_block}")
            else:
                lines.append(cleaned_block)
                
        # Fallback to absolute root plain text conversion if no target blocks were hit
        if not lines:
            full_text = soup.get_text(separator=" ", strip=True)
            lines = [re.sub(r'\s+', ' ', line) for line in full_text.splitlines() if line.strip()]
                    
        # Join everything with double-newlines for scannability and clean up extra whitespace
        return "\n\n".join(lines)
        
    def normalize_text(self, text: str) -> str:
        if text.startswith("<") and text.endswith(">"):
            return self.parse_html(text)

        return text

    def run(self, record: IngestedItem) -> NormalizedItem:
        norm_url = self.normalize_url(record.url)
        if norm_url == "" or norm_url is None:
            norm_url = None
        norm_published_dt = self.normalize_datetime(record.published_at)
        norm_received_dt = self.normalize_datetime(record.received_at)
        norm_title = self.normalize_text(record.title)
        norm_content = self.normalize_text(record.content)
        norm_author = self.normalize_text(record.author)

        # normalizing metadata
        if "document_url" in record.metadata.keys():
            norm_doc_url = self.normalize_url(record.metadata["document_url"])
            if norm_doc_url == "" or norm_doc_url is None:
                norm_doc_url = None
            record.metadata["document_url"] = norm_doc_url

        return NormalizedItem(
            record_id=record.record_id,
            source=record.source,
            source_type=record.source_type,
            title=norm_title,
            content=norm_content,
            author=norm_author.lower(),
            url=norm_url,
            language=record.language,
            published_at=norm_published_dt,
            received_at=norm_received_dt,
            metadata=record.metadata
        )


        
