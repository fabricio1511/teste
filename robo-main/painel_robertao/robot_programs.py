"""Poses e sequencias do controle geral, no mesmo SQLite do painel."""
import json
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field, StrictInt, field_validator

from .catalogo import BY_ID
from .dominio import StrictModel


class NamedProgram(StrictModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Informe um nome.")
        return value.strip()


class RobotPose(NamedProgram):
    targets: dict[str, StrictInt] = Field(min_length=1, max_length=40)

    @field_validator("targets")
    @classmethod
    def known_targets(cls, targets):
        if any(key not in BY_ID or not BY_ID[key]["simulation_enabled"] or
               not 0 <= value <= 180 for key, value in targets.items()):
            raise ValueError("Articulacao ou angulo invalido.")
        return targets


class RobotSequence(NamedProgram):
    steps: list[str] = Field(min_length=1, max_length=100)
    settle_ms: int = Field(default=500, strict=True, ge=0, le=5000)


def register_robot_programs(router, library):
    base = "/painel/api/v1/robot-programs"

    def prepare(db):
        db.execute("""CREATE TABLE IF NOT EXISTS robot_programs (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL
        )""")

    @router.get(base)
    def list_programs():
        with library.connect() as db:
            prepare(db)
            rows = db.execute("SELECT id, kind, data FROM robot_programs ORDER BY rowid")
            return [dict(id=row["id"], kind=row["kind"], **json.loads(row["data"])) for row in rows]

    def save(kind, body, program_id=None):
        data = body.model_dump()
        with library.connect() as db:
            prepare(db)
            if kind == "sequence":
                pose_ids = {row[0] for row in db.execute("SELECT id FROM robot_programs WHERE kind='pose'")}
                if set(body.steps) - pose_ids:
                    raise HTTPException(409, "A sequencia contem uma pose inexistente.")
            if program_id is None:
                program_id = uuid4().hex
                db.execute("INSERT INTO robot_programs VALUES (?, ?, ?)", (program_id, kind, json.dumps(data)))
            else:
                result = db.execute("UPDATE robot_programs SET data=? WHERE id=? AND kind=?",
                                    (json.dumps(data), program_id, kind))
                if result.rowcount != 1:
                    raise HTTPException(404, "Programa inexistente.")
        return dict(id=program_id, kind=kind, **data)

    @router.post(base + "/poses", status_code=201)
    def create_pose(body: RobotPose):
        return save("pose", body)

    @router.put(base + "/poses/{program_id}")
    def update_pose(program_id: str, body: RobotPose):
        return save("pose", body, program_id)

    @router.post(base + "/sequences", status_code=201)
    def create_sequence(body: RobotSequence):
        return save("sequence", body)

    @router.put(base + "/sequences/{program_id}")
    def update_sequence(program_id: str, body: RobotSequence):
        return save("sequence", body, program_id)

    def remove(kind, program_id, confirmed):
        """Apaga somente o registro pedido; nunca toca na biblioteca nem nas calibracoes."""
        if confirmed is not True:
            raise HTTPException(409, "Confirme a exclusao.")
        with library.connect() as db:
            prepare(db)
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM robot_programs WHERE id=? AND kind=?", (program_id, kind)).fetchone() is None:
                raise HTTPException(404, "Programa inexistente.")
            if kind == "pose":
                usam = [json.loads(row["data"])["name"] for row in
                        db.execute("SELECT data FROM robot_programs WHERE kind='sequence' ORDER BY rowid")
                        if program_id in json.loads(row["data"])["steps"]]
                if usam:
                    raise HTTPException(409, "Pose usada nas sequencias: " + ", ".join(usam) + ".")
            db.execute("DELETE FROM robot_programs WHERE id=? AND kind=?", (program_id, kind))
        return dict(id=program_id, kind=kind, deleted=True)

    @router.delete(base + "/poses/{program_id}")
    def delete_pose(program_id: str, confirmed: bool = False):
        return remove("pose", program_id, confirmed)

    @router.delete(base + "/sequences/{program_id}")
    def delete_sequence(program_id: str, confirmed: bool = False):
        return remove("sequence", program_id, confirmed)
