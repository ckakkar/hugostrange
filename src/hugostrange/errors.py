"""Exception hierarchy for the hugostrange pipeline."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from hugostrange.schema.scene import RequiredParam


class HugostrangeError(Exception):
    """Base class for all pipeline errors."""


class UnresolvedParamsError(HugostrangeError):
    """Raised when geometry generation is attempted with unresolved required params.

    This is the enforcement point of the Phase 0.5 contract: the pipeline stops
    and asks instead of silently defaulting dimensions.
    """

    def __init__(self, params: list[RequiredParam]) -> None:
        self.params = params
        names = ", ".join(p.param for p in params)
        super().__init__(
            f"{len(params)} required param(s) unresolved: {names}. "
            "Resolve them (CLI: `hugostrange params resolve`) before geometry generation."
        )


class UnknownParamError(HugostrangeError):
    """Raised when resolving a param id that is not in the scene's required_params."""


class SegmentationUnavailableError(HugostrangeError):
    """Raised when a segmentation backend is requested but not installed/trained."""


class BlenderNotFoundError(HugostrangeError):
    """Raised when no Blender executable can be located for render dispatch."""


class SceneValidationError(HugostrangeError):
    """Raised when a scene graph fails structural validation beyond schema checks."""
