"""The all-zero and the all-one UUIDs."""

from uuid import UUID

NIL = UUID(int=0)
MAX = UUID(int=(1 << 128) - 1)
