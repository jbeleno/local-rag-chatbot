"""Reasons a file cannot be used. The code is what the interface translates."""


class DocumentError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
