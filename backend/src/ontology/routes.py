from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import Field, ValidationError

from .analysis import Report, analyze, interpret
from .model import LINKS, SOURCES, WORKFLOWS, Model, StrictModel, current, publish
from .query import Query, query
from ..catalog import Catalog
from ..database import connect
from ..dsh import dsh_reply
from ..errors import ApiError
from ..orders import Orders
from ..storefront import Tracking


class Publication(StrictModel):
    base: int
    model: dict


class Question(StrictModel):
    question: str = Field(min_length=2, max_length=1000)


class Action(StrictModel):
    version: int
    value: int | None = Field(default=None, ge=0, le=100000000)
    expected: int | None = Field(default=None, ge=0, le=100000000)
    tracking: Tracking | None = None


def validate(data):
    try:
        return Model.model_validate(data)
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        raise ApiError("模型校验失败 " + ".".join(map(str, first["loc"])) + " " + first["msg"]) from exc


def routes(config):
    router = APIRouter(prefix="/api/admin/ontology")
    filename = config.filename

    @router.get("")
    def settings(version: int | None = None):
        with connect(filename) as db:
            active, model = current(db)
            versions = [
                dict(row)
                for row in db.execute("SELECT id,actor,created FROM ontology_versions ORDER BY id DESC")
            ]
            selected = active if version is None else version
            if selected != active:
                model = current(db, selected)[1]
            return {
                "active": active,
                "version": selected,
                "model": model,
                "versions": versions,
                "actions": WORKFLOWS,
                "sources": SOURCES,
                "links": LINKS,
                "mode": config.mode,
            }

    @router.post("/validate")
    def check(data: Publication):
        model = validate(data.model)
        return {"objects": len(model.objects), "links": len(model.links)}

    @router.post("/publish")
    def save(data: Publication, request: Request):
        actor = request.state.user["login"] if request.state.user else "local"
        return {"version": publish(filename, data.base, validate(data.model), actor)}

    @router.post("/query")
    def lookup(data: Query):
        with connect(filename) as db:
            return query(db, data, customer=None)

    @router.post("/report")
    def report(data: Report):
        with connect(filename) as db:
            return analyze(db, data)

    @router.post("/assistant")
    def ask(data: Question, request: Request):
        if config.mode == "demo":
            return report(interpret(data.question))
        try:
            result = dsh_reply(
                data.question, [], str(uuid4()), config, [], request.state.customer, operations=True
            )
        except TimeoutError as error:
            raise ApiError("经营助手超时，请使用分析面板。", 504) from error
        except Exception as error:
            raise ApiError("经营助手暂时不可用，请使用分析面板。", 502) from error
        return {"summary": result["reply"], "rows": []}

    @router.post("/action/{action}/{key}")
    def execute(action: Literal["price", "stock", "ship"], key: str, data: Action):
        if action == "ship":
            if not data.tracking:
                raise ApiError("请输入运单信息。")
            result = Orders(filename).transition(
                key, "ship", data.tracking.model_dump(), version=data.version
            )
            return {"status": result["status"]}
        if data.expected is None or data.value is None:
            raise ApiError("请提供原值和目标值。")
        return Catalog(filename).adjust(key, action, data.expected, data.value, data.version)

    return router
