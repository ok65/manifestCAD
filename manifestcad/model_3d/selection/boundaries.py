"""Identify visible sharp boundaries and physical corners on a generated body."""


def pickable_boundaries(solid):
    from collections import Counter
    from OCP.BRep import BRep_Tool
    from OCP.GeomAbs import GeomAbs_C0

    seams = {
        edge for face in solid.faces() for edge in face.edges()
        if BRep_Tool.IsClosed_s(edge.wrapped, face.wrapped)
    }
    edges = [
        edge for edge in solid.edges()
        if edge not in seams and BRep_Tool.MaxContinuity_s(edge.wrapped) == GeomAbs_C0
    ]
    # A closed rim has a start vertex at the seam, but no physical corner there.
    incidence = Counter(vertex for edge in edges for vertex in edge.vertices())
    corners = [vertex for vertex, count in incidence.items() if count > 1]
    return edges, corners
