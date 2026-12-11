"""Diagnostic part 3: same as part 1, but sleep much longer (10s) to test
whether Chroma's local persistent client has a background compaction/sync
interval that eventually makes a freshly-upserted point visible to ANN
query() without any other action.
"""
import sys
import time
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import faq_index_service as fis_module
from app.services.embedding_service import embedding_service
from app.services import cache_service
from app.services.vector_search import vector_search_service

embedding_service.load()

tmp_dir = Path(tempfile.mkdtemp(prefix="diag_chroma3_"))
service = fis_module.faq_index_service
fis_module._CHROMA_DIR = tmp_dir
service._client = None
service._collection = None
service.build()

CACHE_QUESTION = "Do you sell gift cards for birthdays?"
entry_id = cache_service.insert(
    question=CACHE_QUESTION, answer="Test-only answer.",
    category="generated", language="en",
)
print("inserted:", entry_id)

for wait_s in [0, 2, 5, 10, 15]:
    if wait_s:
        time.sleep(wait_s)
    results = vector_search_service.search(CACHE_QUESTION, top_k=3)
    found = any(r.id == entry_id for r in results)
    total_waited = sum([0, 2, 5, 10, 15][:[0,2,5,10,15].index(wait_s)+1])
    print(f"after ~{total_waited}s total wait -> found in top3: {found}  top1={results[0].id if results else None}")
