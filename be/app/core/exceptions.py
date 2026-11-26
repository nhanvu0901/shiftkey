class ServiceError(Exception):
    """A user-readable service failure without credentials or provider output."""


class AIError(ServiceError):
    pass


class ConfigurationError(ServiceError):
    pass
