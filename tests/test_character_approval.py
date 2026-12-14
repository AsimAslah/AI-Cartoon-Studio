from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

import app.services.timeline.http as http_module
from app.services.timeline.characters import (
    CharacterApprovalNotFound,
    CharacterReferenceStore,
    CorruptCharacterReference,
)
from app.services.timeline.contracts import (
    CharacterMediaApprovalDraft,
    CharacterReferenceDraft,
    TimelineClip,
    TimelineMediaKind,
)
from app.services.timeline.http import router
from app.services.timeline.projects import TimelineProjectStore
from tests.test_advertisement_workflow import create_media
from tests.test_timeline import media_store, mp4_bytes


def character_draft() -> CharacterReferenceDraft:
    return CharacterReferenceDraft(
        name="Sheru Bhai",
        character_type="anthropomorphic",
        visual_description="White anthropomorphic lion in an ivory suit.",
        facial_features="White lion face, thick mane, visible muzzle.",
        clothing_accessories="Ivory suit and sunglasses.",
        color_palette="White, ivory and gold.",
        body_proportions="Tall upright lion.",
    )


def approval(media_id, **updates) -> CharacterMediaApprovalDraft:
    values = {
        "media_id": media_id,
        "source": "imported",
        "facial_features_match": True,
        "clothing_match": True,
        "colors_match": True,
        "body_proportions_match": True,
        "original_preserved": True,
        "notes": "Reviewed frame by frame.",
    }
    values.update(updates)
    return CharacterMediaApprovalDraft(**values)


def test_versioned_traits_and_revision_aware_approval(tmp_path):
    store = CharacterReferenceStore(tmp_path / "characters")
    media_id = uuid4()
    created = store.create(character_draft())
    assert created.schema_version == "1.1"
    assert created.character_type == "anthropomorphic"

    rejected = store.approve_media(
        created.reference_id,
        approval(media_id, body_proportions_match=False),
    )
    assert rejected.media_approvals[-1].approved is False
    with pytest.raises(CharacterApprovalNotFound):
        store.require_current_approval(
            created.reference_id,
            rejected.media_approvals[-1].approval_id,
            media_id,
        )

    approved = store.approve_media(created.reference_id, approval(media_id))
    approval_record = approved.media_approvals[-1]
    assert approval_record.approved is True
    assert store.require_current_approval(
        created.reference_id, approval_record.approval_id, media_id
    ) == approval_record

    updated = store.update(
        created.reference_id,
        character_draft().model_copy(update={"facial_features": "Updated reviewed face."}),
    )
    assert updated.revision == 2
    with pytest.raises(CharacterApprovalNotFound, match="current explicit approval"):
        store.require_current_approval(created.reference_id, approval_record.approval_id, media_id)


def test_schema_10_record_loads_with_defaults_and_unknown_version_fails(tmp_path):
    store = CharacterReferenceStore(tmp_path / "characters")
    record = store.create(character_draft().model_copy(update={"schema_version": "1.0"}))
    path = store.data_dir / f"{record.reference_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for field in (
        "character_type",
        "facial_features",
        "color_palette",
        "body_proportions",
        "revision",
        "media_approvals",
    ):
        payload.pop(field, None)
    path.write_text(json.dumps(payload), encoding="utf-8")
    loaded = store.get(record.reference_id)
    assert loaded.schema_version == "1.0"
    assert loaded.revision == 1
    assert loaded.media_approvals == []

    payload["schema_version"] = "99.0"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CorruptCharacterReference, match="Unsupported"):
        store.get(record.reference_id)


def test_timeline_accepts_only_current_approved_character_clip(tmp_path, monkeypatch):
    media = media_store(tmp_path)
    clip = create_media(media, tmp_path, "reviewed.mp4", mp4_bytes(), TimelineMediaKind.CLIP)
    characters = CharacterReferenceStore(tmp_path / "characters")
    monkeypatch.setattr(http_module, "_media", media)
    monkeypatch.setattr(http_module, "_projects", TimelineProjectStore(tmp_path / "projects"))
    monkeypatch.setattr(http_module, "_characters", characters)
    app = FastAPI()
    app.include_router(router)

    with TestClient(app) as client:
        character = client.post(
            "/api/timeline/characters", json=character_draft().model_dump(mode="json")
        )
        assert character.status_code == 201
        reference_id = character.json()["reference_id"]
        approved = client.post(
            f"/api/timeline/characters/{reference_id}/approvals",
            json=approval(clip.media_id).model_dump(mode="json"),
        )
        assert approved.status_code == 201
        approval_id = approved.json()["media_approvals"][-1]["approval_id"]
        project = {
            "schema_version": "1.2",
            "name": "Approved character timeline",
            "character_reference_ids": [reference_id],
            "clips": [{
                "media_id": str(clip.media_id),
                "order": 0,
                "character_reference_id": reference_id,
                "character_approval_id": approval_id,
            }],
        }
        assert client.post("/api/timeline/projects", json=project).status_code == 201

        project["clips"][0]["character_approval_id"] = str(uuid4())
        response = client.post("/api/timeline/projects", json=project)
        assert response.status_code == 422
        assert "current explicit manual approval" in response.json()["detail"]


def test_clip_requires_paired_reference_and_approval_ids():
    with pytest.raises(ValidationError, match="supplied together"):
        TimelineClip(order=0, media_id=uuid4(), character_reference_id=uuid4())
