"""Adapters: one module per source format. Each exposes NAME and
extract(path, ctx, emit) -> stats dict, and emits records in the shape
described in clerk/core.py. Register new ones here."""
from . import opr_text_index, probate_xlsx, dcm_xlsx, index_book_reads, page_class, doc_csv_index, index_transcript, crosby_pipe, ocr_index, prebuilt_jsonl, hockley_pipe, midland_pipe

REGISTRY = {m.NAME: m for m in (opr_text_index, probate_xlsx, dcm_xlsx, index_book_reads, page_class, doc_csv_index, index_transcript, crosby_pipe, ocr_index, prebuilt_jsonl, hockley_pipe, midland_pipe)}
