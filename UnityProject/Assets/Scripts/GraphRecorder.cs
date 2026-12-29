using System;
using System.IO;
using System.Text;
using UnityEngine;

// Records one JSON line per graph in a separate file for each simulation.
public class GraphRecorder : IDisposable    // allows for the implementation for the Dispose() method
{
    private StreamWriter writer;
    private bool stopped;

    public void SaveGraph(SemanticSceneGraph graph)
    {
        if (stopped) return;

        try
        {
            if (writer == null) // the file is created only at the first graph received
            {
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                string folder = Path.Combine(home, "Desktop", "Graphs");
                Directory.CreateDirectory(folder);

                string path = Path.Combine(folder, $"graphs_{DateTime.Now:yyyyMMdd_HHmmss_fffffff}.jsonl");
                FileStream file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.Read);
                writer = new StreamWriter(file, new UTF8Encoding(false));
                Debug.Log($"Recording scene graphs to {path}");
            }

            writer.WriteLine(JsonUtility.ToJson(graph));
            // Keep completed snapshots readable even if Unity exits unexpectedly.
            writer.Flush();
        }
        catch (Exception error) when (error is IOException || error is UnauthorizedAccessException)
        {
            Debug.LogError($"Graph recording stopped: {error.Message}");
            Dispose();
        }
    }

    public void Dispose()
    {
        if (stopped) return;
        stopped = true;
        try
        {
            writer?.Dispose();
        }
        catch (IOException error)
        {
            Debug.LogError($"Could not finish writing scene graphs: {error.Message}");
        }
    }
}
