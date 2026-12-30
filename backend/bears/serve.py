"""The image's server (`docker-entrypoint.sh`): Bears' app on every interface, at `BEARS_PORT`."""

import uvicorn

from bears.config import settings


def main() -> None:
    uvicorn.run("bears.main:app", host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
