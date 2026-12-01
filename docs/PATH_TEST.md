# Simulated navmesh walking

`game_path_test(start=[x,z], end=[x,z])` and
`python -m unturned_mcp.cli path-test PEI 143.7755127 -505.9446411 23.9906006 -560.9541626`
search baked `Navigation_*.dat` triangles. This is a geometric simulation, **not**
an in-game bot. A real U3DS bot needs a plugin or client and is a separate task.

Triangles are indexed by shared 3D vertices within 0.0001 m; triangles with the
same three vertices are deduplicated, including reversed winding. A* weights edges
by 3D centroid distance. The generated route includes shared-edge midpoints or
shared vertices, triangle centroids and endpoint projections. Intermediate points
are no more than 2 m apart, and corners are retained to avoid cutting across them.

Inputs are X/Z coordinates. They must be inside world and loaded terrain bounds.
The nearest triangle and its interpolated 3D projection and XZ distance are returned;
points more than 0.0001 m outside the navmesh return `off_mesh`. Other outcomes are
`no_navmesh` and `no_path`. If XZ overlaps stacked floors, selection is ambiguous
because the API receives no Y coordinate. The 4 m coverage grid estimates coverage
at sampled points, not physical collision or a real navigation run. `max_gap_m`
is the longest sampled consecutive uncovered distance.

Vertex-only contacts count as graph connections, as requested, even where a real
character may not fit. Partially overlapping triangles with different vertices are
not merged; disjoint baked regions cannot be connected by the simulation. Dynamic
obstacles, character size, movement physics and actual server navigation are not
validated. Exact duplicate triangles are removed, not arbitrary overlapping meshes.

On this machine, PEI spawn `(143.7755, -505.9446)` to the Charlottetown location
marker `(23.9906, -560.9542)` found a 164.37 m route in 0.34 s including graph
and coverage-grid construction. It used 42,642 deduplicated triangles, expanded 52,
and measured 97.39% sample coverage and a 2.0 m maximum sampled gap. Timings vary.
