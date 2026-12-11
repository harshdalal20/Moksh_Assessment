"""Exercise recovery from persisted checkpoints and competing job claims."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.main import create_app
from app.models.drawing import Drawing
from app.models.job import ProcessingJob
from app.models.supplementary import TitleBlock
from app.workers.job_runner import create_job
from app.workers.recovery import LEASE_SECONDS, claim_job


def test_restart_resumes_saved_steps_without_repeating_ai(tmp_path: Path, monkeypatch):
    settings = Settings(DATABASE_URL=f"sqlite:///{tmp_path / 'restart.db'}",
                        STORAGE_ROOT=str(tmp_path / 'storage'), GEMINI_API_KEY='test-only')
    engine = get_engine(settings.database_url)
    Base.metadata.create_all(engine)
    original = settings.storage_root_path / 'originals' / 'drawing.png'
    original.parent.mkdir(parents=True)
    Image.new('RGB', (800, 600), 'white').save(original)

    def unexpected_ai(*_args, **_kwargs):
        raise AssertionError('A completed extraction checkpoint was executed again')

    for name in ('_extract_title_block_from_crop_gemini', '_extract_bom_from_crop_gemini',
                 '_extract_callouts_from_region_gemini'):
        monkeypatch.setattr(f'app.services.extraction.hybrid_extractor.{name}', unexpected_ai)

    with SessionLocal(bind=engine) as db:
        drawing = Drawing(filename='drawing.png', source_type='user_upload', source_format='png',
                          file_path='originals/drawing.png', mime_type='image/png',
                          width=800, height=600, channels=3)
        db.add(drawing)
        db.commit()
        job = create_job(db, 'hybrid_extraction', target_id=drawing.id, initial_checkpoints={
            'request': {'mode': 'hybrid'},
            'completed_steps': ['programmatic_vector', 'title_block', 'bom_table', 'tile_0'],
            'data': {'title_block': {'drawing_number': 'RECOVERED-001', 'title': 'Recovered drawing'},
                     'bom_table': [], 'tile_0': []},
        })
        job.status = 'processing'
        job.updated_at = datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS + 1)
        db.commit()
        job_id, drawing_id = job.id, drawing.id

    # A new application process discovers the abandoned job using only database state.
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        deadline = time.monotonic() + 10
        while True:
            response = client.get(f'/api/v1/jobs/{job_id}')
            status = response.json()['status']
            if status in {'completed', 'failed'} or time.monotonic() > deadline:
                break
            time.sleep(0.05)
        assert status == 'completed', response.json()
        assert response.json()['checkpoints']['request']['mode'] == 'hybrid'
        assert response.json()['retry_count'] == 0

    with SessionLocal(bind=engine) as db:
        assert db.query(TitleBlock).filter_by(drawing_id=drawing_id).one().drawing_number == 'RECOVERED-001'


def test_only_one_runner_can_claim_and_active_leases_are_not_recovered(tmp_path: Path):
    url = f"sqlite:///{tmp_path / 'claims.db'}"
    engine = get_engine(url)
    Base.metadata.create_all(engine)
    with SessionLocal(bind=engine) as db:
        job = create_job(db, 'hybrid_extraction')
        job_id = job.id
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: claim_job(url, job_id), range(2)))
    assert sorted(results) == [False, True]
    assert not claim_job(url, job_id)
    with SessionLocal(bind=engine) as db:
        job = db.get(ProcessingJob, job_id)
        job.updated_at = datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS + 1)
        db.commit()
    assert claim_job(url, job_id)
    with SessionLocal(bind=engine) as db:
        job = db.get(ProcessingJob, job_id)
        job.status = 'completed'
        db.commit()
    assert not claim_job(url, job_id)
