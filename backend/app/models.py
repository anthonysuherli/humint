import uuid
from datetime import datetime, date
from decimal import Decimal

from sqlalchemy import String, Text, Numeric, Float, DateTime, Date, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
import enum


class Base(DeclarativeBase):
    pass


class InvestigationStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    complete = "complete"
    failed = "failed"


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_name: Mapped[str] = mapped_column(String(500))
    person_names: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default=InvestigationStatus.pending.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    company: Mapped["Company | None"] = relationship(back_populates="investigation", uselist=False)
    persons: Mapped[list["Person"]] = relationship(back_populates="investigation")
    news_items: Mapped[list["NewsItem"]] = relationship(back_populates="investigation")
    findings: Mapped[list["Finding"]] = relationship(back_populates="investigation")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    legal_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    formation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    business_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    registration_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    funding_total: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    latest_round: Mapped[str | None] = mapped_column(String(100), nullable=True)
    investors: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    sec_cik: Mapped[str | None] = mapped_column(String(20), nullable=True)
    offering_amount: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    exemption_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    investigation: Mapped["Investigation"] = relationship(back_populates="company")


class Person(Base):
    __tablename__ = "persons"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    full_name: Mapped[str] = mapped_column(String(300))
    roles: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    education: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    patents: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    publications: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    investigation: Mapped["Investigation"] = relationship(back_populates="persons")


class NewsItem(Base):
    __tablename__ = "news_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    headline: Mapped[str] = mapped_column(String(1000))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    published_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)

    investigation: Mapped["Investigation"] = relationship(back_populates="news_items")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    entity_type: Mapped[str] = mapped_column(String(20))
    entity_name: Mapped[str] = mapped_column(String(500))
    facet: Mapped[str] = mapped_column(String(50))
    category: Mapped[str] = mapped_column(String(100))
    content: Mapped[dict] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    source_query: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    extraction_method: Mapped[str] = mapped_column(String(50))
    extraction_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    crawl_timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_from_snippet: Mapped[bool] = mapped_column(default=False)
    provenance_chain: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    dedup_group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    investigation: Mapped["Investigation"] = relationship(back_populates="findings")
