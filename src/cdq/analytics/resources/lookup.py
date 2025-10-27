from .reports import reports


class ResourceLookup:

    @classmethod
    def getinfo(cls, report_id: str):
        r = reports.get(report_id)
        if r is None:
            raise ValueError(f"unable to find {report_id}")
        return r
