from .handlers import LocalFileHandler, S3Handler
from .request import ReportRequest, request
from .response import HandledResponse, ResultContext
from .settings import Settings

_handlers = {
    "local": LocalFileHandler,
    "s3": S3Handler,
}


class ReportingClient:
    def handle_standard_report(self, request: ReportRequest):
        handler = _handlers.get(Settings.filesystem)

        if not handler:
            raise ValueError(f"Unknown filesystem from config: {Settings.filesystem}")

        return handler.handle(request)

    def submit(self, request: ReportRequest):
        return self.handle_standard_report(request)


def client():
    return ReportingClient()
