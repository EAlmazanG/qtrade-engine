import json
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from qtrade_engine.backtest import ShareExecutionCosts
from qtrade_research.backtest import estimate_study_cost, quote_entry, validate_costs
from sqlalchemy import JSON, String, UniqueConstraint, delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db.base import Base
from app.db.session import get_session
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.model import FeeMarket as Market
from app.modules.datasets.series_catalog import describe
from app.modules.datasets.storage import first_close

router = APIRouter(prefix="/fee-profiles", tags=["research fees"])
Database = Annotated[Session, Depends(get_session)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Amount = Annotated[
    str,
    StringConstraints(strict=True, max_length=64, pattern=r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$"),
]


class FeeRecord(Base):
    __tablename__ = "research_fee_profiles"
    __table_args__ = (UniqueConstraint("market", "source", "name"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    market: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(200))
    costs: Mapped[dict[str, str]] = mapped_column(JSON)
    position: Mapped[int]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    market: Market
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[^\x00-\x1f]+$"
        ),
    ]
    costs: dict[str, Amount]
    replace_id: Identifier | None = None
    legacy: bool = False


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    market: str
    source: str
    costs: dict[str, str]


@router.get("")
def catalog(db: Database, market: Market | None = None) -> list[View]:
    query = select(FeeRecord).order_by(FeeRecord.position, FeeRecord.name)
    if market:
        query = query.where(FeeRecord.market == market)
    return [View.model_validate(row) for row in db.scalars(query)]


def remove(db: Session, key: str, market: str | None = None, name: str | None = None) -> None:
    query = delete(FeeRecord).where(FeeRecord.id == key, FeeRecord.source == "")
    if market:
        query = query.where(FeeRecord.market == market, FeeRecord.name == name)
    if not db.scalar(query.returning(FeeRecord.id)):
        raise HTTPException(409, "Unknown, changed or read-only fee profile")


@router.post("/{key}/delete")
def discard(
    key: Identifier, db: Database, confirmation: Annotated[dict[str, str], Body()]
) -> dict[str, str]:
    if confirmation != {"id": key}:
        raise HTTPException(422, "Confirm the profile ID")
    remove(db, key)
    db.commit()
    return {"id": key}


@router.post("")
def save(body: Profile, db: Database) -> View:
    try:
        model = validate_costs(body.costs)
    except ValueError as exc:
        raise HTTPException(422, "Invalid profile costs") from exc
    if isinstance(model, ShareExecutionCosts) and body.market != "us":
        raise HTTPException(422, "Per-share fees require US equities")
    if body.replace_id:
        if body.legacy:
            raise HTTPException(422, "Imports cannot replace profiles")
        remove(db, body.replace_id, body.market, body.name)
    digest = sha256(json.dumps(body.costs, sort_keys=True).encode()).hexdigest()
    names = [body.name]
    if body.legacy:
        names.append(f"{body.name[:51]} · {digest[:10]}")
    for name in names:
        key = sha256(f"{body.market}/{name}/{digest}".encode()).hexdigest()
        db.execute(
            insert(FeeRecord)
            .values(
                id=key, market=body.market, name=name, costs=body.costs, source="", position=1000
            )
            .on_conflict_do_nothing()
        )
        row = db.get(FeeRecord, key)
        if row:
            result = View.model_validate(row)
            db.commit()
            return result
    raise HTTPException(409, "Profile changed. Refresh before updating")


JobKind = Literal["runs", "experiments", "patterns"]
type Origins = dict[str, dict[str, object]]


class FeeOrigin(Base):
    __tablename__ = "research_fee_origins"
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    recorded_at: Mapped[str] = mapped_column(String(40))
    profiles: Mapped[Origins] = mapped_column(JSON)


def record_origins(db: Session, kind: JobKind, job_id: str, profiles: Origins) -> None:
    if not profiles:
        return
    digest = sha256(
        json.dumps(profiles, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    db.execute(
        insert(FeeOrigin)
        .values(
            kind=kind,
            job_id=job_id,
            digest=digest,
            profiles=profiles,
            recorded_at=datetime.now(UTC).isoformat(),
        )
        .on_conflict_do_nothing()
    )


@router.get("/origins/{kind}/{job_id}")
def origins(kind: JobKind, job_id: Identifier, db: Database) -> list[dict[str, object]]:
    rows = db.scalars(
        select(FeeOrigin)
        .where(FeeOrigin.kind == kind, FeeOrigin.job_id == job_id)
        .order_by(FeeOrigin.recorded_at, FeeOrigin.digest)
    )
    return [
        {"recorded_at": row.recorded_at, "digest": row.digest, "profiles": row.profiles}
        for row in rows
    ]


class FeeChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Identifier
    spread_bps: Amount | None = None
    slippage_bps: Amount | None = None

    def resolve(self, db: Session, dataset: DatasetRecord, snapshots: Origins) -> dict[str, str]:
        record = db.get(FeeRecord, self.id)
        market = describe(db, [dataset])[0].fee_market
        if not record or record.market != market:
            raise ValueError("Unknown or incompatible fee profile")
        costs = dict(record.costs)
        if record.source:
            if self.spread_bps is None or self.slippage_bps is None:
                raise ValueError("Public profiles require explicit spread and slippage")
            costs.update(spread_bps=self.spread_bps, slippage_bps=self.slippage_bps)
        elif self.spread_bps is not None or self.slippage_bps is not None:
            raise ValueError("Saved profiles already include spread and slippage")
        snapshots[dataset.id] = {
            "instrument": dataset.instrument,
            "profile": View.model_validate(record).model_dump(),
            "effective_costs": costs,
            "choice": self.model_dump(exclude_none=True),
        }
        return costs

    def apply(
        self, db: Session, dataset: DatasetRecord, parameters: object, snapshots: Origins
    ) -> None:
        if not isinstance(parameters, dict) or "costs" in parameters:
            raise ValueError("Provide parameters and omit costs when selecting a profile")
        parameters["costs"] = self.resolve(db, dataset, snapshots)


class StudyFee(FeeChoice):
    reference_price: Amount | None = None
    quantity: Amount | None = None

    def estimate(self, db: Session, dataset: DatasetRecord, snapshots: Origins) -> Decimal:
        rate = estimate_study_cost(
            validate_costs(self.resolve(db, dataset, snapshots)),
            self.reference_price,
            self.quantity,
            equity=not dataset.spot,
        )
        snapshots[dataset.id]["cost_bps"] = format(rate, "f")
        return rate


class Estimate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    market: Market
    costs: dict[str, Amount]
    reference_price: Amount | None = None
    quantity: Amount | None = None


@router.post("/estimate")
def estimate(body: Estimate) -> dict[str, str]:
    try:
        bps = estimate_study_cost(
            validate_costs(body.costs),
            body.reference_price,
            body.quantity,
            equity=body.market == "us",
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"message": str(exc)}) from exc
    return {"cost_bps": format(bps, "f")}


class EntryOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: Identifier
    initial_cash: Amount
    order_quantity: Amount
    costs: dict[str, Amount]


@router.post("/entry")
def preview_entry(body: EntryOrder, db: Database) -> dict[str, str]:
    dataset = db.get(DatasetRecord, body.dataset_id)
    if dataset is None or dataset.archived:
        raise HTTPException(404, detail={"message": "Active dataset not found"})
    try:
        costs = validate_costs(body.costs)
        quote = quote_entry(
            costs,
            first_close(db, dataset),
            Decimal(body.order_quantity),
            Decimal(body.initial_cash),
            equity=not dataset.spot,
        )
    except (ValueError, DecimalException) as exc:
        raise HTTPException(422, detail={"message": "Check dataset, size and costs"}) from exc
    return {
        "reference_price": str(quote.reference_price),
        "execution_price": str(quote.execution_price),
        "commission": str(quote.commission),
        "required_cash": str(quote.required_cash),
        "shortfall": str(quote.shortfall),
    }
