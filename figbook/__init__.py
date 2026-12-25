"""figbook: know where every figure came from, and be able to draw it again."""


class FigError(Exception):
    """A problem to show to the user as is, without a traceback."""
