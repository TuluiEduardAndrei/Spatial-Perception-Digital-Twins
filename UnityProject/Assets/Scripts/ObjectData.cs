using System;
using UnityEngine;

/*
 * Defines the data structures for incoming scene data and persistent object tracking.
 * Uses incremental averaging for position and color estimation, Welford's online
 * algorithm for covariance estimation, and squared Mahalanobis distance for
 * data association across successive observations.
 */
[Serializable]
public class ObjectData
{
    public string id;
    public string className;

    public Vector3 extractedPosition;
    public Vector3 extractedRotation;

    public Vector3 scale;

    public Color color;
}

[Serializable]
public class SceneData
{
    public string sceneName;
    public ObjectData[] objects;
}

[System.Serializable]
public class TrackedObject : ObjectData
{
    public bool rendered;

    public float renderedTime;
    public float deletedTime;
    public float observationTime;

    public Vector3 meanPosition;
    public float[,] covarianceAccumulator = new float[3, 3];
    public int observationCount;

    public Vector3 renderedPosition;
    public Vector3 renderedRotation;

    public TrackedObject(ObjectData data)
    {
        id = data.id;
        className = data.className;
        color = data.color;
        if (data.scale == Vector3.zero)
        {
            scale = Vector3.one;
        }
        else
        {
            scale = data.scale;
        }

        extractedPosition = data.extractedPosition;
        extractedRotation = data.extractedRotation;

        renderedPosition = data.extractedPosition;
        renderedRotation = data.extractedRotation;

        rendered = false;

        renderedTime = -1f;
        observationTime = -1f;
    }


    /* Welford's Online Algorithm */
    public void UpdateStatistics(Vector3 position)
    {
        observationCount ++;

        Vector3 delta = position - meanPosition;

        meanPosition += delta / observationCount;

        Vector3 delta2 = position - meanPosition;

        for (int i = 0; i < 3; i++)
        {
            for (int j = 0; j < 3; j++)
            {
                covarianceAccumulator[i, j] += delta[i] * delta2[j];
            }
        }
    }

    public double MahalanobisSquared(Vector3 position)
    {
        if (observationCount == 0)
            return double.PositiveInfinity;

        Vector3 d = position - meanPosition;

        // Initial uncertainty and regularization
        const double sigma = 0.05;
        double variance = sigma * sigma;

        // Covariance matrix elements
        double scale = 1.0 / Math.Max(1, observationCount - 1);

        double C(int i, int j) => covarianceAccumulator[i, j] * scale;

        // Cholesky decomposition
        double l00 = Math.Sqrt(C(0, 0) + variance);

        double l10 = C(1, 0) / l00;
        double l20 = C(2, 0) / l00;

        double l11 = Math.Sqrt(C(1, 1) + variance - l10 * l10);

        double l21 = (C(2, 1) - l20 * l10) / l11;

        double l22 = Math.Sqrt(C(2, 2) + variance - l20 * l20 - l21 * l21);

        // Forward substitution
        double x = d.x / l00;
        double y = (d.y - l10 * x) / l11;
        double z = (d.z - l20 * x - l21 * y) / l22;

        // Squared Mahalanobis distance
        return (x * x + y * y + z * z) / (1.0 + 1.0 / observationCount);
    }

    public void UpdateColor(Color newColor)
    {
        color += (newColor - color) / observationCount;
    }
}
