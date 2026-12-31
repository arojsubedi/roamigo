from alembic import context
from sqlalchemy import create_engine

from roamigo.accounts import models as accounts
from roamigo.db import Base
from roamigo.plans import models as plans
from roamigo.questions import models as questions
from roamigo.settings import Settings
from roamigo.sharing import models as sharing
from roamigo.suggestions import models as suggestions

# Import each feature's mappings before comparing the shared metadata.
__all__ = ["accounts", "plans", "questions", "sharing", "suggestions"]

url = context.config.attributes.get("database_url") or Settings().database_url
engine = create_engine(url, hide_parameters=True)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
