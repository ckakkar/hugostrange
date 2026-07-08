"""hugostrange — parametric 3D scene reconstruction from 2D architectural drafts.

Pipeline: ingestion → segmentation → scene graph (single source of truth) →
parameter resolution → geometry generation → Cycles render. See CLAUDE.md for
the full architecture spec.
"""

from hugostrange.schema.scene import SCHEMA_VERSION, Scene

__version__ = "0.1.0"

__all__ = ["SCHEMA_VERSION", "Scene", "__version__"]
