from app.db.models import User
from sqlalchemy import inspect
from app.core.config import Settings
from app.db.session import create_engine, create_session_factory, init_db
import tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
settings = Settings(environment='test', data_dir=root/'data', uploads_dir=root/'uploads', chroma_dir=root/'chroma', db_auto_create=True, log_level='WARNING')
engine = create_engine(settings)
init_db(engine)

# Check the actual column definition
insp = inspect(engine)
cols = insp.get_columns('users')
for c in cols:
    print(f'{c["name"]}: nullable={c["nullable"]}, type={c["type"]}')

tmp.cleanup()