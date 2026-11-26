from pydantic import BaseModel, Field


class RetrieveRequest(BaseModel):
    query: str
    filters: dict = Field(default_factory=dict)
    top_k: int = 10
    doc_types: list[str] = Field(default_factory=list)
    sensitivity_levels: list[str] = Field(default_factory=lambda: ["public", "confidential"])


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    source_ref: str
    doc_type: str
    page_number: int | None
    slide_number: int | None
    text_preview: str
    relevance_score: float


class ChunkWithCitation(BaseModel):
    text: str
    citation: Citation


class RetrieveResponse(BaseModel):
    query: str
    chunks: list[ChunkWithCitation]
    total_retrieved: int
    retrieval_time_ms: float
    # F02: ok | not_needed | failed — "failed" means retrieval (RRF) order and scores were kept
    rerank_status: str = "not_needed"


class EvalRequest(BaseModel):
    questions: list[dict]  # [{question, ground_truth, contexts}]


class ExplainedChunkScore(BaseModel):
    chunk_id: str
    dense_score: float | None = None
    sparse_score: float | None = None
    rrf_score: float
    rerank_score: float | None = None


class RetrieveExplainResponse(BaseModel):
    query: str
    chunks: list[ChunkWithCitation]
    total_retrieved: int
    retrieval_time_ms: float
    rerank_status: str = "not_needed"
    scores: list[ExplainedChunkScore]
