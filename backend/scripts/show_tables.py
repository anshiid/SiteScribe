from sqlalchemy import inspect

from app.db.session import engine

print(sorted(inspect(engine).get_table_names()))
