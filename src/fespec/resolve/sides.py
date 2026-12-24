"""Which domain elements lie beside an edge or face, for normals that point out of a domain."""

from collections.abc import Sequence

import numpy as np

from fespec.cells import reference_cell
from fespec.kinematics import Carrier
from fespec.resolve.domains import ResolvedDomain
from fespec.resolve.mesh_index import FloatArray, IntArray, MeshIndex
from fespec.resolve.topology import Topology

__all__ = ["Sides"]


class Sides:
    """Centroids of the domain elements on each side of every shared edge and face."""

    def __init__(
        self, index: MeshIndex, topology: Topology, domains: Sequence[ResolvedDomain]
    ) -> None:
        self.index = index
        self.topology = topology
        self.names = [d.name for d in domains]
        self.dims = {d.formulation.dim for d in domains}
        self._by: dict[Carrier, tuple[IntArray, FloatArray, IntArray]] = {}
        for carrier in (Carrier.EDGE, Carrier.FACE):
            ids: list[IntArray] = []
            centroids: list[FloatArray] = []
            owners: list[IntArray] = []
            for d, domain in enumerate(domains):
                for element_type, table in domain.blocks.items():
                    ents = topology.elements.get(element_type)
                    if ents is None:
                        continue
                    local = ents.edges if carrier is Carrier.EDGE else ents.faces
                    if local.shape[1] == 0 or (carrier is Carrier.EDGE) != (
                        domain.formulation.dim == 2
                    ):
                        continue
                    cell = reference_cell(element_type)
                    centroid = index.nodes[table.connectivity[:, : cell.vertices]].mean(axis=1)
                    found = local[table.rows]
                    keep = found >= 0
                    ids.append(found[keep])
                    centroids.append(np.repeat(centroid, found.shape[1], axis=0)[keep.ravel()])
                    owners.append(np.full(int(keep.sum()), d, dtype=np.intp))
            if ids:
                all_ids = np.concatenate(ids)
                order = np.argsort(all_ids, kind="stable")
                self._by[carrier] = (
                    all_ids[order],
                    np.concatenate(centroids)[order],
                    np.concatenate(owners)[order],
                )

    def find(
        self, carrier: Carrier, entities: IntArray, domain: int | None
    ) -> tuple[IntArray, FloatArray]:
        """Per entity: number of touching domain elements (of ``domain`` if set), one centroid."""
        count = np.zeros(len(entities), dtype=np.intp)
        centroid = np.zeros((len(entities), 3))
        found = self._by.get(carrier)
        if found is None:
            return count, centroid
        ids, centroids, owners = found
        if domain is not None:
            mine = owners == domain
            ids, centroids = ids[mine], centroids[mine]
        lo = np.searchsorted(ids, entities, side="left")
        hi = np.searchsorted(ids, entities, side="right")
        count = np.where(entities >= 0, hi - lo, 0).astype(np.intp)
        one = count == 1
        centroid[one] = centroids[lo[one]]
        return count, centroid
