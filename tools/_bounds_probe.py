
import numpy as np
import UnityPy

BUNDLE = r"C:\Program Files (x86)\Steam\steamapps\common\Unturned\Bundles\core.masterbundle"
env = UnityPy.load(BUNDLE)
keys = list(env.container.keys())


def quat_matrix(q):
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def local_matrix(t):
    m = np.eye(4)
    m[:3, :3] = quat_matrix(t.m_LocalRotation) @ np.diag(
        [t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z])
    m[:3, 3] = [t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z]
    return m


def transform_bounds(go, mat, out):
    t = None
    for c in go.m_Component:
        comp = c.component.read()
        name = type(comp).__name__
        if name == "Transform":
            t = comp
        if hasattr(comp, "m_Mesh"):
            mesh = comp.m_Mesh.read()
            aabb = mesh.m_LocalAABB
            cx, cy, cz = aabb.m_Center.x, aabb.m_Center.y, aabb.m_Center.z
            ex, ey, ez = aabb.m_Extent.x, aabb.m_Extent.y, aabb.m_Extent.z
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sz in (-1, 1):
                        p = np.array([cx + sx * ex, cy + sy * ey, cz + sz * ez, 1.0])
                        w = mat @ p
                        out.append(w[:3])
    if t is not None:
        for cp in t.m_Children:
            ct = cp.read()
            cg = ct.m_GameObject.read()
            transform_bounds(cg, mat @ local_matrix(ct), out)


def find_key(folder):
    needle = f"/{folder.lower()}/"
    for k in keys:
        if needle in k.lower() and k.lower().endswith("object.prefab"):
            return k
    return None


for folder in ("Fence_Wood_0", "House_01", "House_07", "Pine_1", "Birch_1", "AC_0"):
    key = find_key(folder)
    if not key:
        print(folder, "NO KEY")
        continue
    go = env.container[key].read()
    root = next(c.component.read() for c in go.m_Component if type(c.component.read()).__name__ == "Transform")
    root_m = np.eye(4)
    root_m[:3, :3] = quat_matrix(root.m_LocalRotation) @ np.diag(
        [root.m_LocalScale.x, root.m_LocalScale.y, root.m_LocalScale.z])
    points = []
    transform_bounds(go, root_m, points)
    if not points:
        print(folder, "no mesh")
        continue
    arr = np.array(points)
    mn, mx = arr.min(axis=0), arr.max(axis=0)
    print(folder, "min", np.round(mn, 2), "max", np.round(mx, 2),
          "size", np.round(mx - mn, 2), "meshes", len(points) // 8)
