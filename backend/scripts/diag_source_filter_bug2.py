"""Diagnostic part 2: compute true cosine similarity of the cache entry's
own stored embedding vs the query embedding, bypassing Chroma's ANN search
entirely, to see whether the embedding itself is a near-perfect match that
HNSW is simply failing to surface.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import faq_index_service as fis_module
from app.services.embedding_service import embedding_service
from app.services import cache_service

embedding_service.load()

tmp_dir = Path(tempfile.mkdtemp(prefix="diag_chroma2_"))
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

collection = service.get_collection()
total = collection.count()
print("total entries:", total)

all_data = collection.get(include=["embeddings", "documents"])
ids = all_data["ids"]
embs = np.array(all_data["embeddings"])
q_emb = embedding_service.encode_queries([CACHE_QUESTION])[0]

sims = embs @ q_emb  # normalized vectors -> dot product == cosine similarity
order = np.argsort(-sims)
print("True top-5 by manual cosine similarity (bypassing Chroma ANN):")
for i in order[:5]:
    print(" ", ids[i], "sim=", sims[i])

idx = ids.index(entry_id)
print()
print(f"Cache entry {entry_id} manual similarity:", sims[idx], "-> rank", list(order).index(idx) + 1, "of", total)
