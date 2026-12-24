from collections.abc import Iterable


class ConfigFileNotFoundError(Exception):
    """Denotes failing to find configuration file."""

    def __init__(self, message: str, locations: Iterable[object], *args: object) -> None:
        self.message = message
        self.locations = ", ".join(str(location) for location in locations)
        super().__init__(message, locations, *args)

    def __str__(self) -> str:
        return f"Config File {self.message} Not Found in {self.locations}"


class RemoteConfigError(Exception):
    """Denotes encountering an error while trying to
    pull the configuration from the remote provider.
    """

    def __init__(self, message: str, *args: object) -> None:
        self.message = message
        super().__init__(message, *args)

    def __str__(self) -> str:
        return f"Remote Configuration Error {self.message}"


class UnsupportedConfigError(Exception):
    """Denotes encountering an unsupported configuration file type."""

    def __init__(self, message: str, *args: object) -> None:
        self.message = message
        super().__init__(message, *args)

    def __str__(self) -> str:
        return f"Unsupported Config Type {self.message}"


class UnsupportedRemoteProviderError(Exception):
    """Denotes encountering an unsupported remote provider.
    Currently only etcd, consul and zookeeper are supported.
    """

    def __init__(self, message: str, *args: object) -> None:
        self.message = message
        super().__init__(message, *args)

    def __str__(self) -> str:
        return f"Unsupported Remote Provider Type {self.message}"
