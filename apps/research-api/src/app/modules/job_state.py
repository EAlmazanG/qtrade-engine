from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column


class JobState:
    generation: Mapped[int] = mapped_column(server_default="0")
    retries: Mapped[list[dict[str, object]]] = mapped_column(JSON, server_default="[]")
