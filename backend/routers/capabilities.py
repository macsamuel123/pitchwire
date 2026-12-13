from typing import List

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import budget, embedding_service, vector_search

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


@router.get("/", response_model=List[schemas.CapabilityRead])
def list_capabilities(db: Session = Depends(get_db)):
    return db.query(models.Capability).order_by(models.Capability.created_at.desc()).all()


@router.get("/{cap_id}", response_model=schemas.CapabilityRead)
def get_capability(cap_id: int, db: Session = Depends(get_db)):
    cap = db.get(models.Capability, cap_id)
    if not cap:
        raise HTTPException(status_code=404, detail=f"Capability {cap_id} not found")
    return cap


@router.post("/", response_model=schemas.CapabilityRead, status_code=201)
@budget.run_scoped("api:capabilities_create")
def create_capability(body: schemas.CapabilityCreate, db: Session = Depends(get_db)):
    cap = models.Capability(**body.model_dump())
    # Auto-embed description if OPENAI_API_KEY is set
    if body.description:
        try:
            cap.vector_embedding = embedding_service.embed(body.description, "capability_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass
    db.add(cap)
    db.commit()
    db.refresh(cap)
    return cap


@router.post("/{cap_id}/embed", response_model=schemas.CapabilityRead)
@budget.run_scoped("api:capabilities_embed")
def embed_capability(cap_id: int, db: Session = Depends(get_db)):
    """(Re-)generate the vector embedding for a capability."""
    cap = db.get(models.Capability, cap_id)
    if not cap:
        raise HTTPException(status_code=404, detail=f"Capability {cap_id} not found")
    if not cap.description:
        raise HTTPException(status_code=400, detail="Capability has no description to embed")
    cap.vector_embedding = embedding_service.embed(cap.description, "capability_embedding")
    db.commit()
    db.refresh(cap)
    return cap


@router.post("/{cap_id}/find-similar", response_model=List[schemas.SimilarCapability])
def find_similar(
    cap_id: int,
    top_k: int = 5,
    db: Session = Depends(get_db),
):
    """Return the top_k capabilities most similar to this one."""
    cap = db.get(models.Capability, cap_id)
    if not cap:
        raise HTTPException(status_code=404, detail=f"Capability {cap_id} not found")
    if cap.vector_embedding is None:
        raise HTTPException(
            status_code=400, detail="Capability has no embedding. POST /{id}/embed first."
        )
    return vector_search.find_similar_capabilities(db, cap.vector_embedding, top_k=top_k)


@router.post("/search", response_model=List[schemas.SimilarCapability])
@budget.run_scoped("api:capabilities_search")
def search_by_text(
    query: str = Body(..., embed=True),
    top_k: int = Body(5, embed=True),
    db: Session = Depends(get_db),
):
    """Semantic search: embed a free-text query and return similar capabilities."""
    embedding = embedding_service.embed(query, "capability_search")
    return vector_search.find_similar_capabilities(db, embedding, top_k=top_k)


@router.put("/{cap_id}", response_model=schemas.CapabilityRead)
@budget.run_scoped("api:capabilities_update")
def update_capability(cap_id: int, body: schemas.CapabilityCreate, db: Session = Depends(get_db)):
    cap = db.get(models.Capability, cap_id)
    if not cap:
        raise HTTPException(status_code=404, detail=f"Capability {cap_id} not found")
    for field, value in body.model_dump().items():
        setattr(cap, field, value)
    if body.description:
        try:
            cap.vector_embedding = embedding_service.embed(body.description, "capability_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass
    db.commit()
    db.refresh(cap)
    return cap


@router.delete("/{cap_id}", status_code=204)
def delete_capability(cap_id: int, db: Session = Depends(get_db)):
    cap = db.get(models.Capability, cap_id)
    if not cap:
        raise HTTPException(status_code=404, detail=f"Capability {cap_id} not found")
    db.delete(cap)
    db.commit()
