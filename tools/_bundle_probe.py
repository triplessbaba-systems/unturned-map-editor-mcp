import UnityPy

BUNDLE = r"C:\Program Files (x86)\Steam\steamapps\common\Unturned\Bundles\core.masterbundle"
env = UnityPy.load(BUNDLE)
keys = list(env.container.keys())
print("house keys", [k for k in keys if "/house_" in k.lower()][:8])


def dump(go, depth=0, max_depth=3):
    t = None
    for c in go.m_Component:
        comp = c.component.read()
        if type(comp).__name__ == "Transform":
            t = comp
        if hasattr(comp, "m_Mesh"):
            mesh = comp.m_Mesh.read()
            print("  " * depth, "MESH", mesh.m_Name,
                  "c", (round(mesh.m_LocalAABB.m_Center.x,2), round(mesh.m_LocalAABB.m_Center.y,2), round(mesh.m_LocalAABB.m_Center.z,2)),
                  "e", (round(mesh.m_LocalAABB.m_Extent.x,2), round(mesh.m_LocalAABB.m_Extent.y,2), round(mesh.m_LocalAABB.m_Extent.z,2)))
    if t is None:
        print("  " * depth, "no transform")
        return
    print("  " * depth, go.m_Name, "pos", (round(t.m_LocalPosition.x,2), round(t.m_LocalPosition.y,2), round(t.m_LocalPosition.z,2)),
          "scale", (round(t.m_LocalScale.x,2), round(t.m_LocalScale.y,2), round(t.m_LocalScale.z,2)), "children", len(t.m_Children))
    if depth >= max_depth:
        return
    for cp in t.m_Children:
        ct = cp.read()
        cg = ct.m_GameObject.read()
        dump(cg, depth + 1, max_depth)


for needle in ("fence_wood_0/object.prefab", "house_1/object.prefab"):
    key = next((k for k in keys if needle in k.lower()), None)
    print("KEY", key)
    if key:
        dump(env.container[key].read())
