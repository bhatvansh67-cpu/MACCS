"""In-process load check (NFR-007): seeds a synthetic TS repo and asserts p95 latencies.

Run: uv --directory backend run python ../scripts/load_test.py --entities 3000
"""

import argparse
import asyncio
import os
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("ENV", "test")
os.environ.setdefault("SESSION_SECRET", "load-test-secret-key-at-least-32-chars")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "100000")
_db = Path(tempfile.mkdtemp()) / "load.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_db}"

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.core.database import get_db  # noqa: E402
from app.core.security import generate_session_token  # noqa: E402
from app.domain.indexing.service import index_repository_snapshot  # noqa: E402
from app.intelligence.snapshot import SnapshotBundle, SnapshotFile  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.models.enums import MemberRole  # noqa: E402
from app.models.identity import Organization, OrganizationMember, User, UserSession  # noqa: E402


def p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1] if len(values) >= 2 else values[0]


async def main(entities: int) -> int:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        user, org = User(username="load", display_name="load"), Organization(name="L", slug="load")
        db.add_all([user, org])
        await db.flush()
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=MemberRole.OWNER))
        raw, h = generate_session_token()
        db.add(UserSession(user_id=user.id, token_hash=h, expires_at=datetime.now(UTC) + timedelta(hours=1)))
        await db.commit()

        app = create_app()

        async def _db():  # type: ignore[no-untyped-def]
            yield db

        app.dependency_overrides[get_db] = _db
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            from app.core.config import get_settings

            c.cookies.set(get_settings().session_cookie_name, raw)
            repo_id = (
                await c.post(
                    "/api/v1/repositories",
                    json={"organization_id": str(org.id), "provider_repo_id": "1", "owner": "o", "name": "big"},
                )
            ).json()["id"]
            per_file = 10
            files = {}
            for i in range(entities // per_file):
                body = "".join(f"export function f{i}_{j}(x: number) {{ return x + {j}; }}\n" for j in range(per_file))
                if i:
                    body = f"import {{ f{i - 1}_0 }} from './m{i - 1}';\n" + body
                files[f"src/m{i}.ts"] = SnapshotFile(path=f"src/m{i}.ts", content=body.encode())
            from uuid import UUID

            await index_repository_snapshot(
                db, organization_id=org.id, repository_id=UUID(repo_id), branch_name="main",
                commit_sha="l" * 10, bundle=SnapshotBundle(files=files),
            )
            for k in range(20):
                await c.post("/api/v1/contexts", json={
                    "repository_id": repo_id, "context_type": "discovery", "title": f"n{k}",
                    "content": f"note {k} about f{k}_0", "source_type": "developer", "source_reference": "l",
                })
            std, cached, graph = [], [], []
            for k in range(30):
                t = time.perf_counter()
                await c.post("/api/v1/contexts/retrieve", json={"repository_id": repo_id, "task": f"f{k}_0 note", "use_cache": False})
                std.append(time.perf_counter() - t)
            await c.post("/api/v1/contexts/retrieve", json={"repository_id": repo_id, "task": "f1_0"})
            for _ in range(30):
                t = time.perf_counter()
                await c.post("/api/v1/contexts/retrieve", json={"repository_id": repo_id, "task": "f1_0"})
                cached.append(time.perf_counter() - t)
            for _ in range(5):
                t = time.perf_counter()
                await c.get(f"/api/v1/repositories/{repo_id}/subgraph?max_nodes=500")
                graph.append(time.perf_counter() - t)
    res = {"standard_p95_s": p95(std), "cached_p95_s": p95(cached), "subgraph_max_s": max(graph)}
    ok = res["standard_p95_s"] < 2 and res["cached_p95_s"] < 0.5 and res["subgraph_max_s"] < 2
    line = f"entities={entities} " + " ".join(f"{k}={v:.3f}" for k, v in res.items()) + f" pass={ok}"
    print(line)
    out = Path(os.environ.get("LOAD_REPORT", ""))
    if out.name:
        out.write_text(f"# Load test\n\n`{line}`\n", encoding="utf-8")
    await engine.dispose()
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--entities", type=int, default=3000)
    sys.exit(asyncio.run(main(ap.parse_args().entities)))
