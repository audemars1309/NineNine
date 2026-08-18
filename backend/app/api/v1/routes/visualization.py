"""3D knowledge-map data — real chunk embeddings projected to 3D via PCA.

The projection is computed from the ACTUAL stored embeddings (no fabricated
relationships). When a query is supplied, the query embedding is projected into
the same PCA space and the chunks the retriever actually selects are flagged, so
the map shows the real "query -> region -> retrieved chunks" relationship.
"""

from __future__ import annotations

import uuid

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.document import Document
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.schemas.common import ApiResponse
from app.services.embeddings import get_embedding_provider
from app.services.retrieval.hybrid import HybridRetriever

router = APIRouter(tags=["visualization"])


class MapQuery(BaseModel):
    query: str


def _fit_pca(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (mean, components[3xd], scale[3]) fitted on the embedding matrix."""
    mean = matrix.mean(axis=0)
    centered = matrix - mean
    # Economy SVD; rows of Vt are principal directions.
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    k = min(3, vt.shape[0])
    components = np.zeros((3, matrix.shape[1]))
    components[:k] = vt[:k]
    projected = centered @ components.T
    scale = np.maximum(np.abs(projected).max(axis=0), 1e-6)
    return mean, components, scale


def _project(vec: np.ndarray, mean: np.ndarray, components: np.ndarray, scale: np.ndarray) -> list[float]:
    p = (vec - mean) @ components.T / scale
    return [round(float(x), 4) for x in p]


def _owned_kb(db: Session, kb_id: uuid.UUID, user: User):
    kb = KnowledgeBaseRepository(db).get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Knowledge base not found.")
    return kb


def _build_points(db: Session, kb_id: uuid.UUID, highlight: set[uuid.UUID] | None = None):
    chunks = DocumentRepository(db).list_current_chunks_for_kb(kb_id)
    if not chunks:
        return [], None
    matrix = np.array([list(c.embedding) for c in chunks], dtype=float)
    mean, components, scale = _fit_pca(matrix)

    doc_ids = {c.document_id for c in chunks}
    names = {
        row.id: row.filename
        for row in db.execute(select(Document.id, Document.filename).where(Document.id.in_(doc_ids))).all()
    }
    points = []
    for c, vec in zip(chunks, matrix, strict=True):
        coords = _project(vec, mean, components, scale)
        points.append({
            "chunk_id": str(c.id),
            "document_id": str(c.document_id),
            "filename": names.get(c.document_id, "document"),
            "page_number": c.page_number,
            "chunk_index": c.chunk_index,
            "snippet": c.content[:120],
            "x": coords[0], "y": coords[1], "z": coords[2],
            "retrieved": highlight is not None and c.id in highlight,
        })
    return points, (mean, components, scale)


@router.get("/knowledge-bases/{kb_id}/embedding-map", response_model=ApiResponse[dict])
def embedding_map(
    kb_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[dict]:
    _owned_kb(db, kb_id, user)
    points, _ = _build_points(db, kb_id)
    return ApiResponse(message="ok", data={"points": points, "query_point": None})


@router.post("/knowledge-bases/{kb_id}/embedding-map/query", response_model=ApiResponse[dict])
def embedding_map_query(
    kb_id: uuid.UUID,
    payload: MapQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    _owned_kb(db, kb_id, user)
    embeddings = get_embedding_provider()
    query_vec = np.array(embeddings.embed_texts([payload.query])[0], dtype=float)

    retrieval = HybridRetriever(db).retrieve(
        kb_id=kb_id, query=payload.query, query_embedding=query_vec.tolist(),
        candidate_pool=20, rerank_top_k=6,
    )
    highlight = {sc.chunk.id for sc in retrieval.candidates}
    points, pca = _build_points(db, kb_id, highlight=highlight)

    query_point = None
    if pca is not None:
        mean, components, scale = pca
        coords = _project(query_vec, mean, components, scale)
        query_point = {"x": coords[0], "y": coords[1], "z": coords[2]}

    return ApiResponse(
        message="ok",
        data={"points": points, "query_point": query_point, "retrieved": [str(i) for i in highlight]},
    )
