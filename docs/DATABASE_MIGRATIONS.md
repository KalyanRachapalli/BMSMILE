# Database migrations

The new local server defaults to data/bmsmiles-web.db. The pre-transformation working database and original data/mobility.db are separate. Core initialization rejects the original path and hard links to it.

To create a copy at an unused path, run the following from the root.

```powershell
python -c "from pathlib import Path; from core.migrations import copy_database; copy_database(Path('data/bmsmiles-development.db'), Path('data/review-copy.db'))"
python -m core.migrations --db data/review-copy.db
```

SQLite’s online backup creates a consistent snapshot. The authoritative migrator runs each ordered SQL file inside one immediate transaction and checks foreign keys and integrity before commit. Migration 012 adds opaque web sessions and institutional ID proof records. Migration 013 adds saved searches and booking pickup messages. Migration 014 added optional campus point and detour defaults to commute preferences; migration 024 removes the unused detour preference and ride arrival deadline/detour columns. The SQLAlchemy engine uses the same schema. For rollback, preserve the candidate and restore a separate copy of the prior snapshot. The original is never needed by the running website.

