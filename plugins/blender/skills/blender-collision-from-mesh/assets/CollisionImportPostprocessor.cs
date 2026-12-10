// Turns the collision meshes made by the blender-collision-from-mesh skill into colliders when
// Unity imports a model. Put this file in an Editor folder (for example Assets/Editor/), then
// reimport the models (right-click > Reimport).
//   UBX_<Mesh>_NN  ->  BoxCollider fitted to the collision mesh
//   UCX_<Mesh>_NN  ->  convex MeshCollider
// The collision object keeps its place in the hierarchy; its MeshRenderer and MeshFilter are
// removed so it is not drawn.
using UnityEditor;
using UnityEngine;

public class CollisionImportPostprocessor : AssetPostprocessor
{
    void OnPostprocessModel(GameObject root)
    {
        foreach (MeshFilter filter in root.GetComponentsInChildren<MeshFilter>(true))
        {
            GameObject go = filter.gameObject;
            bool isBox = go.name.StartsWith("UBX_", System.StringComparison.Ordinal);
            bool isConvex = go.name.StartsWith("UCX_", System.StringComparison.Ordinal);
            Mesh mesh = filter.sharedMesh;
            if ((!isBox && !isConvex) || mesh == null)
                continue;

            if (isBox)
            {
                BoxCollider box = go.AddComponent<BoxCollider>();
                box.center = mesh.bounds.center;
                box.size = mesh.bounds.size;
            }
            else
            {
                MeshCollider hull = go.AddComponent<MeshCollider>();
                hull.sharedMesh = mesh;
                hull.convex = true;
            }

            MeshRenderer meshRenderer = go.GetComponent<MeshRenderer>();
            if (meshRenderer != null)
                Object.DestroyImmediate(meshRenderer, true);
            Object.DestroyImmediate(filter, true);
        }
    }
}
