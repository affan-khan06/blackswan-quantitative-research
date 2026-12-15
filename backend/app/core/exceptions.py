class DataValidationError(ValueError):
    """Raised when source observations violate the documented data contract."""


class ModelEstimationError(RuntimeError):
    """Raised when model estimation cannot produce a defensible result."""


class SimulationError(RuntimeError):
    """Raised when a simulation configuration or generated path is invalid."""
