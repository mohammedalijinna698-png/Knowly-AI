import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Conversation, Document, ResearchReport, User


def create_database_backup(db: Session) -> Dict[str, Any]:
    """Create a timestamped SQLite binary backup or portable JSON snapshot in BACKUP_DIR."""
    backup_dir = settings.backup_path
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    db_url = settings.database_url
    if db_url.startswith("sqlite:///"):
        src_path = Path(db_url[len("sqlite:///") :])
        if src_path.exists():
            dest = backup_dir / f"knowly_backup_{stamp}.db"
            shutil.copy2(src_path, dest)
            return {
                "filename": dest.name,
                "path": str(dest),
                "size_bytes": dest.stat().st_size,
                "format": "sqlite",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

    snapshot = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "users": db.query(User).count(),
            "documents": db.query(Document).count(),
            "conversations": db.query(Conversation).count(),
            "research_reports": db.query(ResearchReport).count(),
        },
    }
    dest = backup_dir / f"knowly_snapshot_{stamp}.json"
    dest.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return {
        "filename": dest.name,
        "path": str(dest),
        "size_bytes": dest.stat().st_size,
        "format": "json_snapshot",
        "created_at": snapshot["exported_at"],
    }


def list_backups() -> List[Dict[str, Any]]:
    backup_dir = settings.backup_path
    if not backup_dir.exists():
        return []
    files = sorted(backup_dir.glob("knowly_*"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": f.name,
            "size_bytes": f.stat().st_size,
            "created_at": datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc).isoformat(),
        }
        for f in files[:20]
    ]
