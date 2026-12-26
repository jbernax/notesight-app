"""Stand-in for `requests`: the browser build must not be able to contact any server."""


class RequestException(OSError):
    pass


class Response:
    pass


class exceptions:  # noqa: N801 - mirrors the `requests.exceptions` module
    RequestException = RequestException


def get(*_args: object, **_kwargs: object) -> Response:
    raise RequestException("Network access is disabled in the browser build")
