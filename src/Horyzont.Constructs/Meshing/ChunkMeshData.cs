using System.Numerics;

using Horyzont.Core.World.Constructs;

namespace Horyzont.Constructs.Meshing;

/// <summary>Output buffers of the mesher; reusable, grow through the array pool and never shrink below the high-water mark.</summary>
public sealed class ChunkMeshData : IDisposable
{
    private readonly PooledBuffer<Vector3> _collision = new();
    private readonly PooledBuffer<CellPos> _lights = new();
    private readonly PooledBuffer<BlockModelInstance> _models = new();

    /// <summary>Greedy-merged cube faces (one render surface per chunk).</summary>
    public MeshSurface Cubes { get; } = new();

    /// <summary>Prefab shapes (<c>BlockShape.Mesh</c>), rotated to their orientation (second render surface).</summary>
    public MeshSurface Shapes { get; } = new();

    /// <summary>Collision triangles, three vertices per triangle (<c>ConcavePolygonShape3D.Data</c>), clockwise front faces.</summary>
    public ReadOnlySpan<Vector3> CollisionFaces => _collision.AsSpan();

    /// <summary>Cells of the lit lamps of the chunk, in construct cells (K6-30 D7); the game puts a light on each.</summary>
    public ReadOnlySpan<CellPos> LightCells => _lights.AsSpan();

    /// <summary>Cells drawn with a 3D model instead of faces (W2-M1), in cell order x, y, z; their collision is in <see cref="CollisionFaces"/>.</summary>
    public ReadOnlySpan<BlockModelInstance> Models => _models.AsSpan();

    /// <summary>True when there is nothing to render and nothing to collide with.</summary>
    public bool IsEmpty => Cubes.IsEmpty && Shapes.IsEmpty && _collision.Count == 0 && _models.Count == 0;

    /// <summary>Empties the buffers, keeping their capacity.</summary>
    public void Clear()
    {
        Cubes.Clear();
        Shapes.Clear();
        _collision.Clear();
        _lights.Clear();
        _models.Clear();
    }

    internal void AddCollisionVertex(Vector3 position) => _collision.Add(position);

    internal void AddLightCell(CellPos cell) => _lights.Add(cell);

    internal void AddModel(BlockModelInstance instance) => _models.Add(instance);

    /// <inheritdoc />
    public void Dispose()
    {
        Cubes.Dispose();
        Shapes.Dispose();
        _collision.Dispose();
        _lights.Dispose();
        _models.Dispose();
    }
}
