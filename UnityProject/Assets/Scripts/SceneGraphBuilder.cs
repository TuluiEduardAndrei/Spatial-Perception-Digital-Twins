using UnityEngine;
using System.Collections.Generic;

/*
 * Builds a semantic scene graph from tracked objects and their rendered counterparts.
 * Uses rule-based logic to determine spatial, support, and comparative relationships
 * between object pairs, generating a timestamped snapshot of the scene.
 */
public static class SceneGraphBuilder
{
    public static SemanticSceneGraph BuildGraph(List<TrackedObject> trackedObjects, List<GameObject> spawnedObjects)
    {
        List<SceneNode> nodes = BuildNodes(trackedObjects, spawnedObjects);
        List<SceneEdge> edges = BuildEdges(nodes);

        SemanticSceneGraph graph = new SemanticSceneGraph(Time.timeAsDouble, nodes, edges);

        return graph;
    }

    private static List<SceneNode> BuildNodes(List<TrackedObject> trackedObjects, List<GameObject> spawnedObjects)
    {
        List<SceneNode> nodes = new();

        for (int i = 0; i < trackedObjects.Count; i++)
        {
            SceneNode node = new SceneNode(trackedObjects[i], spawnedObjects[i]);
            nodes.Add(node);
        }

        return nodes;
    }

    // The maximum number of edges of the graph is:  N * (N - 1)
    private static List<SceneEdge> BuildEdges(List<SceneNode> nodes)
    {
        List<SceneEdge> edges = new();

        for (int i = 0; i < nodes.Count; i++)
        {
            for (int j = 0; j < nodes.Count; j++)
            {
                if (nodes[i].objectId == nodes[j].objectId)
                    continue;

                List<SpatialRelationship> spatial = DetermineSpatialRelationships(nodes[i], nodes[j]);
                List<SupportRelationship> support = DetermineSupportRelationships(nodes[i], nodes[j]);
                List<ComparativeRelationship> comparative = DetermineComparativeRelationships(nodes[i], nodes[j]);

                if (spatial.Count == 0 && support.Count == 0 && comparative.Count == 0)
                    continue;

                SceneEdge edge = new SceneEdge(nodes[i], nodes[j], spatial, support, comparative);
                edges.Add(edge);
            }
        }

        return edges;
    }

    private static List<SpatialRelationship> DetermineSpatialRelationships(SceneNode source, SceneNode target)
    {
        List<SpatialRelationship> relationships = new();
        Bounds a = source.bounds;
        Bounds b = target.bounds;
        Vector3 delta = a.center - b.center;
        float distance = delta.magnitude;

        if (distance <= 1f)
            relationships.Add(SpatialRelationship.NEAR);
        else if (distance >= 2f)
            relationships.Add(SpatialRelationship.FAR_FROM);

        if (delta.y > 0.05f)
            relationships.Add(SpatialRelationship.HIGHER_THAN);
        else if (delta.y < -0.05f)
            relationships.Add(SpatialRelationship.LOWER_THAN);

        bool overlapX = a.min.x < b.max.x && a.max.x > b.min.x;
        bool overlapZ = a.min.z < b.max.z && a.max.z > b.min.z;

        if (overlapX && overlapZ && a.min.y >= b.max.y - 0.001f)    // 1 mm tolerance for float precision in Unity
            relationships.Add(SpatialRelationship.ABOVE);

        if (delta.x < -0.05f)
            relationships.Add(SpatialRelationship.LEFT_OF);
        else if (delta.x > 0.05f)
            relationships.Add(SpatialRelationship.RIGHT_OF);

        return relationships;
    }

    private static List<SupportRelationship> DetermineSupportRelationships(SceneNode source, SceneNode target)
    {
        List<SupportRelationship> relationships = new();
        Bounds a = source.bounds;
        Bounds b = target.bounds;
        bool overlapX = a.min.x < b.max.x && a.max.x > b.min.x;
        bool overlapZ = a.min.z < b.max.z && a.max.z > b.min.z;

        if (!overlapX || !overlapZ)
            return relationships;

        if (a.center.y < b.center.y && Mathf.Abs(a.max.y - b.min.y) <= 0.001f)
            relationships.Add(SupportRelationship.SUPPORTS);
        else if (a.center.y > b.center.y && Mathf.Abs(a.min.y - b.max.y) <= 0.001f)
            relationships.Add(SupportRelationship.STANDING_ON);

        return relationships;
    }

    private static List<ComparativeRelationship> DetermineComparativeRelationships(SceneNode source, SceneNode target)
    {
        List<ComparativeRelationship> relationships = new();

        if (source.className == target.className)
            relationships.Add(ComparativeRelationship.SAME_CLASS_AS);

        Color difference = source.color - target.color;
        Vector3 rgb = new Vector3(difference.r, difference.g, difference.b);
        if (rgb.magnitude <= 0.15f)
            relationships.Add(ComparativeRelationship.SIMILAR_COLOR_AS);

        float brightness = source.color.grayscale - target.color.grayscale;
        if (brightness < -0.1f)
            relationships.Add(ComparativeRelationship.DARKER_THAN);
        else if (brightness > 0.1f)
            relationships.Add(ComparativeRelationship.LIGHTER_THAN);

        Vector3 a = source.bounds.size;
        Vector3 b = target.bounds.size;
        float sourceVolume = a.x * a.y * a.z;
        float targetVolume = b.x * b.y * b.z;

        if (sourceVolume > targetVolume)
            relationships.Add(ComparativeRelationship.BIGGER_THAN);
        else if (targetVolume > sourceVolume)
            relationships.Add(ComparativeRelationship.SMALLER_THAN);

        return relationships;
    }
}
