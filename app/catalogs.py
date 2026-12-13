from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .models import PlaneModel


def by_code(session, directory, code):
    return session.scalars(select(directory).where(directory.code == code)).one()


def plane_model(session, name):
    statement = insert(PlaneModel).values(name=name).on_conflict_do_nothing(
        index_elements=[PlaneModel.name]
    )
    session.execute(statement)
    return session.scalars(select(PlaneModel).where(PlaneModel.name == name)).one()
