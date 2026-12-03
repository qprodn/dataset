class InvalidName(Exception):
    def __init__(self) -> None:
        super().__init__("name is required")


def require_name(name: str) -> str:
    """Projects and literature share one name rule: required, ends trimmed."""
    cleaned = name.strip()
    if cleaned == "":
        raise InvalidName()
    return cleaned
