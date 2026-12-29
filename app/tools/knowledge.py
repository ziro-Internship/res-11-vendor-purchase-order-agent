"""Day 10: keyword (BM25) search over data/knowledge/*.md. No model or network needed."""
import json
import logging
import math
import re
from collections import Counter
from pathlib import Path

from langchain_core.tools import tool

log = logging.getLogger(__name__)
KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "data" / "knowledge"
TOP_K = 3
STOPWORDS = set("a about all an and any are as at be been by can do does for from how i if in is it its may me must "
                "need needs not of on or our should show tell that the their them there this to us we what when "
                "where which who why will with you your policy policies document documents rule rules".split())


def _terms(text: str) -> list[str]:
    words = (w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS)
    # Crude stemming so that "approved", "approval" and "approvals" meet.
    return [re.sub(r"(als|al|ing|ed|es|s|e)$", "", w) if len(w) > 4 else w.rstrip("s") for w in words]


def _chunks() -> list[dict]:
    """One chunk per '##' section, cited as file.md#Heading."""
    chunks = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            log.warning("Skipped unreadable document %s: %s", path.name, type(error).__name__)
            continue
        for section in text.split("\n## ")[1:]:
            heading, _, body = section.partition("\n")
            chunks.append({"source": f"{path.name}#{heading.strip()}", "text": body.strip(),
                           "terms": Counter(_terms(f"{path.stem} {heading} {body}"))})
    if not chunks:
        raise FileNotFoundError("No knowledge documents found")
    return chunks


def retrieve(query: str, k: int = TOP_K) -> list[dict]:
    chunks, wanted = _chunks(), set(_terms(query))
    average = sum(c["terms"].total() for c in chunks) / len(chunks)
    seen_in = Counter(t for c in chunks for t in c["terms"])
    scored = []
    for c in chunks:
        matched = wanted & c["terms"].keys()
        # One shared word in a longer question is too weak to cite.
        if len(matched) < min(2, len(wanted)) or not matched:
            continue
        length = 1.5 * (0.25 + 0.75 * c["terms"].total() / average)
        score = sum(math.log(1 + (len(chunks) - seen_in[t] + 0.5) / (seen_in[t] + 0.5))
                    * c["terms"][t] * 2.5 / (c["terms"][t] + length) for t in matched)
        scored.append((score, c["source"], c["text"]))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [{"source": source, "text": text} for _, source, text in scored[:k]]


@tool
def search_documents(query: str) -> str:
    """Search procurement policies, vendor terms and PO documentation. Cite the returned `source` values."""
    hits = retrieve(query)
    return json.dumps({"found": bool(hits), "count": len(hits), "results": hits}, ensure_ascii=False)
