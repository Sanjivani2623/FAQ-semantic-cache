"""Throwaway diagnostic script (not committed to any functionality) to
investigate the test_source_filter.py failures. Uses its own temp Chroma
dir - never touches backend/data/chroma_db. Safe to delete after use.
"""
import sys
import time
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chromadb
print("chromadb version:", chromadb.__version__)

from app.services import faq_index_service as fis_module
from app.services.embedding_service import embedding_service
from app.services import cache_service
from app.services.vector_search import vector_search_service

embedding_service.load()

tmp_dir = Path(tempfile.mkdtemp(prefix="diag_chroma_"))
print("tmp dir:", tmp_dir)

service = fis_module.faq_index_service
fis_module._CHROMA_DIR = tmp_dir
service._client = None
service._collection = None
service.build()
print("FAQ count after build:", service.count())

CACHE_QUESTION = "Do you sell gift cards for birthdays?"
entry_id = cache_service.insert(
    question=CACHE_QUESTION, answer="Test-only answer.",
    category="generated", language="en",
)
print("inserted:", entry_id)
print("count right after insert:", service.get_collection().count())

# Raw get (no where) - does Chroma even have the row?
raw_get = service.get_collection().get(ids=[entry_id], include=["metadatas", "documents"])
print("raw get by id:", raw_get)

# Raw query with NO where filter at all, immediately after insert.
collection = service.get_collection()
q_emb = embedding_service.encode_queries([CACHE_QUESTION])
raw_query = collection.query(query_embeddings=q_emb.tolist(), n_results=3,
                              include=["documents", "distances"])
print("RAW chroma query (no where), immediately after insert:")
for rid, dist in zip(raw_query["ids"][0], raw_query["distances"][0]):
    print(" ", rid, "sim=", 1 - dist)

print()
print("vector_search_service.search (no source), immediately after insert:")
results = vector_search_service.search(CACHE_QUESTION, top_k=3)
for r in results:
    print(" ", r.id, "sim=", r.similarity)

print()
print("Sleeping 1s, then retrying both paths...")
time.sleep(1.0)

raw_query2 = collection.query(query_embeddings=q_emb.tolist(), n_results=3,
                               include=["documents", "distances"])
print("RAW chroma query (no where), AFTER sleep:")
for rid, dist in zip(raw_query2["ids"][0], raw_query2["distances"][0]):
    print(" ", rid, "sim=", 1 - dist)

results2 = vector_search_service.search(CACHE_QUESTION, top_k=3)
print("vector_search_service.search (no source), AFTER sleep:")
for r in results2:
    print(" ", r.id, "sim=", r.similarity)
