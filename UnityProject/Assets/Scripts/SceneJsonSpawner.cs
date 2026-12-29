using UnityEngine;
using System.Collections.Generic;

/*
 * Manages scene reconstruction in Unity from incoming JSON data.
 * Handles prefab instantiation, persistent object tracking, position and color
 * updates, and spatial alignment with floors, tables, and desks.
 * Generates and stores semantic scene graph snapshots after each scene update.
 */
public class SceneJsonSpawner : MonoBehaviour
{
    public GameObject floor;

    [Header("Prefabs")]
    public GameObject doorPrefab;
    public GameObject backpackPrefab;
    public GameObject humanPrefab;
    public GameObject tablePrefab;
    public GameObject deskPrefab;
    public GameObject monitorPrefab;
    public GameObject laptopPrefab;
    public GameObject chairPrefab;
    public GameObject sofaPrefab;
    public GameObject wardrobePrefab;
    public GameObject sinkPrefab;
    public GameObject windowPrefab;
    public GameObject keyboardPrefab;
    public GameObject whiteboardPrefab;
    public GameObject mousePrefab;
    public GameObject plantPrefab;
    public GameObject bookPrefab;
    public GameObject cabinetPrefab;

    public List<GameObject> spawnedObjects = new List<GameObject>();
    public List<TrackedObject> trackedObjects = new List<TrackedObject>();

    private int nextObjectId = 0;   // needed to have a single global ID for the entire Unity Session, no matter what ID comes from Zed

    // public List<SemanticSceneGraph> graphHistory = new();
    private readonly GraphRecorder graphRecorder = new();

    public void SpawnFromJson(string json)
    {
        SceneData scene = JsonUtility.FromJson<SceneData>(json);

        if (scene == null || scene.objects == null)
        {
            Debug.LogError("Invalid Scene JSON!");
            return;
        }

        // ClearObjectLists(spawnedObjects, trackedObjects);

        // Temporary copy of trackedObjects used to ensure one-to-one matching within each frame.
        List<TrackedObject> availableObjects = new List<TrackedObject>(trackedObjects);

        foreach (ObjectData item in scene.objects)
        {
            TrackedObject newObject = new TrackedObject(item);

            newObject.className = NormalizeClassName(item.className);

            GameObject prefab = GetPrefab(newObject.className);

            if (prefab == null)
            {
                Debug.LogWarning("Unknown prefab" + item.className);
                continue;
            }

            newObject.observationTime = Time.time;

            // Eliminating duplicates across successive observations/frames.
            bool shouldInstantiate = true;

            TrackedObject closestObject = FindClosestObject(newObject, availableObjects);

            if (closestObject != null)
            {
                newObject.rendered = false;
                shouldInstantiate = false;

                closestObject.UpdateStatistics(newObject.extractedPosition);
                closestObject.UpdateColor(newObject.color);

                GameObject obj = spawnedObjects.Find(candidate => candidate != null &&
                                                        candidate.name == closestObject.id);

                if (obj != null)
                {
                    obj.transform.position = closestObject.meanPosition;
                    closestObject.renderedPosition = obj.transform.position;
                    ApplyColor(obj, closestObject.color);
                }
            }

            if (shouldInstantiate == true)
            {
                newObject.id = $"{newObject.className}_{nextObjectId++:D3}";    // needed to have a single global ID for the entire Unity Session, no matter what ID comes from Zed

                newObject.rendered = true;

                newObject.UpdateStatistics(newObject.extractedPosition);

                GameObject obj = Instantiate(prefab, newObject.renderedPosition, Quaternion.Euler(newObject.renderedRotation));

                newObject.renderedTime = Time.time;
                obj.name = newObject.id;
                obj.transform.localScale = Vector3.Scale(prefab.transform.localScale, newObject.scale);
                ApplyColor(obj, newObject.color);

                spawnedObjects.Add(obj);
                trackedObjects.Add(newObject);
            }
        }

        AlignObjectsWithFloor();
        AlignObjectsWithTables();
        AlignObjectsWithDesks();

        SemanticSceneGraph graph = SceneGraphBuilder.BuildGraph(trackedObjects, spawnedObjects);
        // graphHistory.Add(graph);
        graphRecorder.SaveGraph(graph);
    }

    private void OnDestroy()
    {
        graphRecorder.Dispose();
    }

    void ClearObjectLists(List<GameObject> spawnedList, List<TrackedObject> allList)
    {
        foreach (GameObject obj in spawnedList)
        {
            Destroy(obj);
        }

        spawnedList.Clear();
        allList.Clear();
    }

    GameObject GetPrefab(string className)
    {
        switch (className)
        {
            case "door":
                return doorPrefab;
            case "backpack":
                return backpackPrefab;
            case "chair":
                return chairPrefab;
            case "table":
                return tablePrefab;
            case "desk":
                return deskPrefab;
            case "human":
                return humanPrefab;
            case "sofa":
                return sofaPrefab;
            case "monitor":
                return monitorPrefab;
            case "laptop":
                return laptopPrefab;
            case "wardrobe":
                return wardrobePrefab;
            case "sink":
                return sinkPrefab;
            case "window":
                return windowPrefab;
            case "keyboard":
                return keyboardPrefab;
            case "whiteboard":
                return whiteboardPrefab;
            case "mouse":
                return mousePrefab;
            case "plant":
                return plantPrefab;
            case "book":
                return bookPrefab;
            case "cabinet":
                return cabinetPrefab;
            default:
                return null;
        }
    }

    string NormalizeClassName(string className)
    {
        if (string.IsNullOrWhiteSpace(className))
            return null;

        switch (className.Trim().ToLowerInvariant())
        {
            case "door":
                return "door";

            case "backpack":
                return "backpack";

            case "chair":
            case "stool":
                return "chair";

            case "table":
            case "coffee table":
            case "kitchen & dining room table":
                return "table";

            case "desk":
                return "desk";

            case "person":
            case "woman":
            case "man":
            case "boy":
            case "girl":
                return "human";

            case "loveseat":
            case "sofa bed":
            case "studio couch":
            case "couch":
                return "sofa";

            case "computer monitor":
            case "television":
                return "monitor";

            case "laptop":
                return "laptop";

            case "refrigerator":
            case "wardrobe":
            case "closet":
                return "wardrobe";

            case "cabinetry":
            case "cupboard":
            case "bathroom cabinet":
                return "cabinet";

            case "sink":
                return "sink";

            case "window":
                return "window";

            case "computer keyboard":
                return "keyboard";

            case "whiteboard":
                return "whiteboard";

            case "computer mouse":
                return "mouse";

            case "plant":
            case "houseplant":
            case "flowerpot":
                return "plant";

            case "book":
                return "book";

            default:
                return null;
        }
    }

    public void AlignObjectsWithFloor()
    {
        if (floor == null) return;

        float floorY = floor.transform.position.y;

        foreach (TrackedObject objectData in trackedObjects)
        {
            if (!objectData.rendered || (objectData.className != "chair" &&
                objectData.className != "sofa" && objectData.className != "table" &&
                objectData.className != "desk" && objectData.className != "wardrobe" &&
                objectData.className != "door" && objectData.className != "human"))
                continue;

            GameObject obj = spawnedObjects.Find(candidate => candidate != null && candidate.name == objectData.id);

            if (obj == null) continue;

            Bounds objectBounds = GetObjectBounds(obj);
            float offset = floorY - objectBounds.min.y;

            obj.transform.position += Vector3.up * offset;
            objectData.renderedPosition = obj.transform.position;
            objectData.renderedRotation = obj.transform.eulerAngles;
        }
    }

    public void AlignObjectsWithTables()
    {
        foreach (TrackedObject objectData in trackedObjects)
        {
            if (!objectData.rendered || (objectData.className != "laptop" &&
                objectData.className != "monitor" && objectData.className != "keyboard" &&
                objectData.className != "mouse" && objectData.className != "book"))
                continue;

            GameObject obj = spawnedObjects.Find(candidate => candidate != null && candidate.name == objectData.id);

            if (obj == null) continue;

            Bounds objectBounds = GetObjectBounds(obj);

            foreach (TrackedObject tableData in trackedObjects)
            {
                if (tableData.className != "table" || !tableData.rendered) continue;

                GameObject tableObj = spawnedObjects.Find(candidate => candidate != null && candidate.name == tableData.id);

                if (tableObj == null) continue;

                Bounds tableBounds = GetObjectBounds(tableObj);
                Vector3 objectCenter = objectBounds.center;

                bool insideX = objectCenter.x >= tableBounds.min.x && objectCenter.x <= tableBounds.max.x;

                bool insideZ = objectCenter.z >= tableBounds.min.z && objectCenter.z <= tableBounds.max.z;

                if (insideX && insideZ)
                {
                    float offset = tableBounds.max.y - objectBounds.min.y;

                    obj.transform.position += Vector3.up * offset;
                    objectData.renderedPosition = obj.transform.position;

                    break;
                }
            }
        }
    }

    public void AlignObjectsWithDesks()
    {
        foreach (TrackedObject objectData in trackedObjects)
        {
            if (!objectData.rendered || (objectData.className != "laptop" &&
                objectData.className != "monitor" && objectData.className != "keyboard" &&
                objectData.className != "mouse" && objectData.className != "book"))
                continue;

            GameObject obj = spawnedObjects.Find(candidate => candidate != null && candidate.name == objectData.id);

            if (obj == null) continue;

            Bounds objectBounds = GetObjectBounds(obj);

            foreach (TrackedObject deskData in trackedObjects)
            {
                if (deskData.className != "desk" || !deskData.rendered) continue;

                GameObject deskObj = spawnedObjects.Find(candidate => candidate != null && candidate.name == deskData.id);

                if (deskObj == null) continue;

                Bounds deskBounds = GetObjectBounds(deskObj);
                Vector3 objectCenter = objectBounds.center;

                bool insideX = objectCenter.x >= deskBounds.min.x && objectCenter.x <= deskBounds.max.x;

                bool insideZ = objectCenter.z >= deskBounds.min.z && objectCenter.z <= deskBounds.max.z;

                if (insideX && insideZ)
                {
                    float offset = deskBounds.max.y - objectBounds.min.y;

                    obj.transform.position += Vector3.up * offset;
                    objectData.renderedPosition = obj.transform.position;

                    break;
                }
            }
        }
    }

    // Allows the usage of this function from the class SemanticSceneGraph without needing an instance of the class SceneJsonSpawner
    public static Bounds GetObjectBounds(GameObject obj)
    {
        Renderer[] renderers = obj.GetComponentsInChildren<Renderer>();

        Bounds bounds = renderers[0].bounds;

        for (int i = 1; i < renderers.Length; i++)
        {
            bounds.Encapsulate(renderers[i].bounds);
        }

        return bounds;
    }

    void ApplyColor(GameObject obj, Color color)
    {
        Renderer[] renderers = obj.GetComponentsInChildren<Renderer>(true);

        // Allows me to modify the color of an object without modifying the UniversalColor.mat that all objects use
        MaterialPropertyBlock block = new MaterialPropertyBlock();

        foreach (Renderer renderer in renderers)
        {
            renderer.GetPropertyBlock(block);
            block.SetColor("_BaseColor", color);
            renderer.SetPropertyBlock(block);
        }
    }

    // Matches a new detection to the closest known object using Mahalanobis distance.
    TrackedObject FindClosestObject(TrackedObject newObject, List<TrackedObject> availableObjects)
    {
        double minDistance = 7.815; // Squared Mahalanobis distance threshold (95%, 3 degrees of freedom).
        TrackedObject closestObject = null;

        foreach (TrackedObject existingObject in availableObjects)
        {
            // Consider only rendered objects of the same class.
            if (!(existingObject.rendered && existingObject.className == newObject.className))
                continue;

            double distance = existingObject.MahalanobisSquared(newObject.extractedPosition);

            // Keep the closest candidate below the threshold.
            if (distance < minDistance)
            {
                minDistance = distance;
                closestObject = existingObject;
            }
        }

        // Prevent the same object from being matched twice within the current frame.
        if (closestObject != null)
        {
            availableObjects.Remove(closestObject);
        }

        return closestObject;
    }
}
