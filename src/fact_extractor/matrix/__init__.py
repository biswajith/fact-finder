"""The compliance matrix: the buyer's documents cut into blocks, the proposal's parts, the rows, and where each row is
answered. Design: docs/compliance-matrix-proposal.md."""

from .model import ANSWERS, KINDS, NONE, VOLUME, WHOLE, Block, Part, Place, Row
from .service import MatrixService, View, buyer_documents, target_label

__all__ = ["ANSWERS", "KINDS", "NONE", "VOLUME", "WHOLE", "Block", "MatrixService", "Part", "Place", "Row", "View",
           "buyer_documents", "target_label"]
