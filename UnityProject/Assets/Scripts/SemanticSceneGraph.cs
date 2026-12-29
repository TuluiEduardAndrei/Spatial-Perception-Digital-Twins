using UnityEngine;
using System;
using System.Collections.Generic;

/*
 * Defines the data structures of a Semantic Scene Graph.
 * Nodes represent detected objects and their properties, while directed
 * edges describe spatial, support, and comparative relationships between them.
 * Each graph represents a snapshot of the scene at a specific point in time.
 */
public enum SpatialRelationship
{
    NEAR, FAR_FROM, HIGHER_THAN, LOWER_THAN, ABOVE, LEFT_OF, RIGHT_OF
}

public enum SupportRelationship
{
    SUPPORTS, STANDING_ON
}

public enum ComparativeRelationship
{
    SAME_CLASS_AS, SIMILAR_COLOR_AS, DARKER_THAN, LIGHTER_THAN, BIGGER_THAN, SMALLER_THAN
}

[Serializable]
public class SceneEdge
{
    public string sourceId;
    public string targetId;
    public List<SpatialRelationship> spatial = new();
    public List<SupportRelationship> support = new();
    public List<ComparativeRelationship> comparative = new();

    public SceneEdge(SceneNode sourceNode, SceneNode destinationNode,
                        List<SpatialRelationship> spatial, List<SupportRelationship> support, List<ComparativeRelationship> comparative)
    {
        sourceId = sourceNode.objectId;
        targetId = destinationNode.objectId;

        this.spatial = spatial;
        this.support = support;
        this.comparative = comparative;
    }
}

[Serializable]
public class SceneNode
{
    public string objectId;
    public string className;
    public Vector3 renderedPosition;
    public Vector3 meanPosition;
    public Color color;
    public Bounds bounds;
    public int observationCount;

    public SceneNode(TrackedObject trackedObject, GameObject spawnedObject)
    {
        objectId = trackedObject.id;
        className = trackedObject.className;
        renderedPosition = trackedObject.renderedPosition;
        meanPosition = trackedObject.meanPosition;
        color = trackedObject.color;
        observationCount = trackedObject.observationCount;

        bounds = SceneJsonSpawner.GetObjectBounds(spawnedObject);
    }
}

[Serializable]
public class SemanticSceneGraph
{
    private static int nextGraphId = 0;
    public int graphId;
    public double timestamp;
    public List<SceneNode> nodes = new();
    public List<SceneEdge> edges = new();

    public SemanticSceneGraph(double timestamp, List<SceneNode> nodes, List<SceneEdge> edges)
    {
        this.graphId = nextGraphId++;
        this.timestamp = timestamp;
        this.nodes = nodes;
        this.edges = edges;
    }
}
