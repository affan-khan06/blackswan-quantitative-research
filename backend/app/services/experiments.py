from __future__ import annotations

from sqlalchemy import inspect, select, text

from app.database.models import Experiment
from app.database.session import Base, SessionLocal, engine


def initialize():
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("experiments")}
    with engine.begin() as connection:
        if "initial_capital" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE experiments ADD COLUMN initial_capital FLOAT NOT NULL DEFAULT 1000000"
                )
            )
        if "model_version" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE experiments ADD COLUMN model_version VARCHAR(32) NOT NULL DEFAULT '0.1.0'"
                )
            )
        if "model_configuration" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE experiments ADD COLUMN model_configuration JSON NOT NULL DEFAULT '{}' "
                )
            )


def save_experiment(record: Experiment) -> None:
    with SessionLocal() as session:
        session.merge(record)
        session.commit()


def list_experiments() -> list[Experiment]:
    with SessionLocal() as session:
        return list(
            session.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(100))
        )


def get_experiment(identifier: str) -> Experiment | None:
    with SessionLocal() as session:
        return session.get(Experiment, identifier)
