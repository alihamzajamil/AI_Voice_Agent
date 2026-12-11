"""Text-only conversation persistence and a bounded recent context window."""

from pathlib import Path
from time import time_ns
from uuid import uuid4

from sqlalchemy import JSON, ForeignKey, delete, event, func, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class ConversationMissing(Exception):
    pass


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str | None]
    updated_at: Mapped[int]


class SavedTurn(Base):
    __tablename__ = "voice_turns"

    sequence: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    turn_id: Mapped[str] = mapped_column(unique=True)
    transcript: Mapped[str]
    reply: Mapped[str]
    latency_ms: Mapped[dict[str, float]] = mapped_column(JSON)
    tools: Mapped[list[str]] = mapped_column(JSON)

    def public(self) -> dict:
        return {
            "turn_id": self.turn_id, "transcript": self.transcript, "reply": self.reply,
            "latency_ms": self.latency_ms, "tools": self.tools,
        }


class ConversationStore:
    def __init__(self, database_url: str, root: Path):
        url = make_url(database_url)
        if url.drivername != "sqlite+aiosqlite" or not url.database or url.host or url.query:
            raise ValueError("DATABASE_URL must name a local sqlite+aiosqlite database file.")
        if url.database != ":memory:":
            path = (root / url.database).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            url = url.set(database=str(path))
        self.engine = create_async_engine(url)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

        @event.listens_for(self.engine.sync_engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.close()

    async def __aenter__(self):
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        except BaseException:
            await self.engine.dispose()
            raise
        return self

    async def __aexit__(self, *_):
        await self.engine.dispose()

    async def create(self) -> str:
        identifier = str(uuid4())
        async with self.sessions.begin() as session:
            session.add(Conversation(id=identifier, updated_at=time_ns()))
        return identifier

    async def summaries(self) -> list[dict]:
        async with self.sessions() as session:
            rows = await session.scalars(select(Conversation).order_by(Conversation.updated_at.desc()))
            return [{"id": row.id, "title": row.title} for row in rows]

    async def turns(self, identifier: str, *, recent: bool = False) -> list[SavedTurn]:
        async with self.sessions() as session:
            if await session.get(Conversation, identifier) is None:
                raise ConversationMissing(identifier)
            query = select(SavedTurn).where(SavedTurn.conversation_id == identifier)
            if recent:
                latest = list(await session.scalars(query.order_by(SavedTurn.sequence.desc()).limit(6)))
                return latest[::-1]
            return list(await session.scalars(query.order_by(SavedTurn.sequence)))

    async def append(self, identifier: str, turn_id: str, transcript: str, reply: str,
                     latency_ms: dict[str, float], tools: list[str]) -> None:
        title = " ".join(transcript.split())[:100]
        async with self.sessions.begin() as session:
            result = await session.execute(update(Conversation).where(Conversation.id == identifier).values(
                title=func.coalesce(Conversation.title, title), updated_at=time_ns(),
            ))
            if not result.rowcount:
                raise ConversationMissing(identifier)
            session.add(SavedTurn(conversation_id=identifier, turn_id=turn_id, transcript=transcript,
                                  reply=reply, latency_ms=latency_ms, tools=tools))

    async def delete(self, identifier: str) -> None:
        async with self.sessions.begin() as session:
            result = await session.execute(delete(Conversation).where(Conversation.id == identifier))
            if not result.rowcount:
                raise ConversationMissing(identifier)
