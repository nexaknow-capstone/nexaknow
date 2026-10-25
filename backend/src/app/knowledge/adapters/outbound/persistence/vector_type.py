from sqlalchemy.types import UserDefinedType


# a pgvector column without an extra dependency: values travel as pgvector's
# text form "[0.1,0.2,...]" and are parsed back into floats
class Vector(UserDefinedType):
    cache_ok = True

    def __init__(self, dimensions: int):
        self.dimensions = dimensions

    def get_col_spec(self, **kw) -> str:
        return f"vector({self.dimensions})"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            return "[" + ",".join(repr(float(x)) for x in value) + "]"

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return [float(x) for x in value.strip("[]").split(",") if x]
            return [float(x) for x in value]

        return process


def to_vector_literal(values: list[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in values) + "]"
