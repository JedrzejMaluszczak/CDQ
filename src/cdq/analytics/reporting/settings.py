from cdq.configuration.properties import ReportingBatchSize, ReportingFilesystemType


class Settings:
    batch_size = ReportingBatchSize()
    filesystem = ReportingFilesystemType()
