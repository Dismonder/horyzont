using Godot;

using Horyzont.Constructs.Meshing;
using Horyzont.Core.World.Blocks;
using Horyzont.Core.World.Constructs;
using Horyzont.Game.Physics;

namespace Horyzont.Game.Constructs;

/// <summary>One 16³ chunk of a construct: an optional render mesh, the block models and an optional static collision body.</summary>
public sealed partial class ConstructChunkNode : Node3D
{
    private readonly List<ChunkLamp> _lamps = [];
    private readonly Dictionary<string, ModelBatch> _modelBatches = [];
    private readonly List<string> _unusedBatches = [];
    private int _modelInstanceCount;
    private MeshInstance3D? _meshInstance;
    private StaticBody3D? _body;
    private CollisionShape3D? _shape;

    /// <summary>Creates the node at the chunk's position inside its construct.</summary>
    /// <param name="chunk">Chunk position.</param>
    public ConstructChunkNode(ChunkPos chunk)
    {
        Chunk = chunk;
        Name = $"Chunk_{chunk.X}_{chunk.Y}_{chunk.Z}";
        Position = new Vector3(chunk.X * ConstructChunk.Size, chunk.Y * ConstructChunk.Size, chunk.Z * ConstructChunk.Size);
    }

    /// <summary>Position of the chunk in its construct.</summary>
    public ChunkPos Chunk { get; }

    /// <summary>The render mesh instance, null in collision-only mode or for chunks without visible faces.</summary>
    public MeshInstance3D? MeshInstance => _meshInstance;

    /// <summary>The collision body, null while the chunk has no collision.</summary>
    public StaticBody3D? Body => _body;

    /// <summary>Number of render surfaces (0, 1 or 2).</summary>
    public int SurfaceCount => _meshInstance?.Mesh?.GetSurfaceCount() ?? 0;

    /// <summary>Number of collision triangles.</summary>
    public int CollisionTriangleCount => (_shape?.Shape as ConcavePolygonShape3D)?.Data.Length / 3 ?? 0;

    /// <summary>Number of model instances in all the MultiMeshes of the chunk (a lamp has two: its body and its glass).</summary>
    public int ModelInstanceCount => _modelInstanceCount;

    /// <summary>True when the node holds no mesh, no block model and no collision body.</summary>
    public bool IsEmpty => _meshInstance is null && _body is null && _modelBatches.Count == 0;

    /// <summary>The lit lamps of this chunk (K6-30); <see cref="Client.Blocks.BlockLights"/> turns the nearest ones into lights.</summary>
    public IReadOnlyList<ChunkLamp> Lamps => _lamps;

    /// <summary>Replaces the lit lamps of the chunk (main thread).</summary>
    /// <param name="lamps">The lamps from the latest mesher result.</param>
    public void SetLamps(ReadOnlySpan<ChunkLamp> lamps)
    {
        _lamps.Clear();
        foreach (var lamp in lamps)
        {
            _lamps.Add(lamp);
        }
    }

    /// <summary>Replaces the render mesh with the mesher output (main thread). Without visuals (collision-only mode) no mesh is kept.</summary>
    /// <param name="cubes">Prepared cube surface arrays, or null.</param>
    /// <param name="shapes">Prepared prefab shape surface arrays, or null.</param>
    /// <param name="visuals">Materials; null in collision-only mode.</param>
    public void ApplyMesh(Godot.Collections.Array? cubes, Godot.Collections.Array? shapes, BlockVisuals? visuals)
    {
        var mesh = visuals is null ? null : ChunkMeshUploader.CreateMesh(cubes, shapes);
        if (mesh is null)
        {
            ClearMesh();
            return;
        }

        if (_meshInstance is null)
        {
            _meshInstance = new MeshInstance3D { Name = "Mesh", MaterialOverride = visuals!.Material };
            AddChild(_meshInstance);
        }

        _meshInstance.Mesh = mesh;
    }

    /// <summary>
    /// Replaces the block models of the chunk (main thread): one MultiMeshInstance3D per mesh part used, reused while the chunk is rebuilt.
    /// Each instance sits in the centre of its cell, turned like the prefab shapes of the mesher; the custom data carries the colour of the
    /// light in linear space and 1 for a lit lamp (the glass shader). Without a library no model is kept.
    /// </summary>
    /// <param name="instances">The models of the latest mesher result.</param>
    /// <param name="table">Render table of the world session.</param>
    /// <param name="library">Model meshes; null in collision-only mode.</param>
    public void ApplyModels(ReadOnlySpan<BlockModelInstance> instances, BlockRenderTable table, BlockModelLibrary? library)
    {
        ArgumentNullException.ThrowIfNull(table);
        foreach (var batch in _modelBatches.Values)
        {
            batch.Items.Clear();
        }

        if (library is not null)
        {
            foreach (var instance in instances)
            {
                ref readonly var info = ref table.Get(instance.TypeId);
                if (info.Model is not { } model)
                {
                    continue;
                }

                var transform = new Transform3D(Orient(instance.Orientation), new Vector3(instance.X + 0.5f, instance.Y + 0.5f, instance.Z + 0.5f));
                var custom = default(Color);
                if (info.Light is { } light)
                {
                    var linear = BlockVisuals.FromRgba8(light.Color).SrgbToLinear();
                    custom = new Color(linear.R, linear.G, linear.B, instance.FunctionState != 0 ? 1f : 0f);
                }

                switch (info.Function)
                {
                    case BlockFunctionKind.Door:
                        AddModelPart(library, model, BlockModelLibrary.DoorPartName(instance.FunctionState != 0, instance.Part), transform, custom);
                        break;
                    case BlockFunctionKind.Light:
                        AddModelPart(library, model, BlockModelLibrary.BodyPart, transform, custom);
                        AddModelPart(library, model, BlockModelLibrary.GlassPart, transform, custom);
                        break;
                    default:
                        AddModelPart(library, model, BlockModelLibrary.BodyPart, transform, custom);
                        break;
                }
            }
        }

        _modelInstanceCount = 0;
        _unusedBatches.Clear();
        foreach (var (key, batch) in _modelBatches)
        {
            var count = batch.Items.Count;
            if (count == 0)
            {
                _unusedBatches.Add(key);
                continue;
            }

            if (batch.MultiMesh.InstanceCount != count)
            {
                batch.MultiMesh.InstanceCount = count;
            }

            for (var i = 0; i < count; i++)
            {
                batch.MultiMesh.SetInstanceTransform(i, batch.Items[i].Transform);
                batch.MultiMesh.SetInstanceCustomData(i, batch.Items[i].Custom);
            }

            _modelInstanceCount += count;
        }

        foreach (var key in _unusedBatches)
        {
            var node = _modelBatches[key].Node;
            _modelBatches.Remove(key);
            RemoveChild(node);
            node.Free();
        }
    }

    /// <summary>What was handed to one instance of a mesh part. For engine tests: a headless engine keeps no instance data of a MultiMesh.</summary>
    internal (Transform3D Transform, Color Custom) ModelInstance(string model, string part, int index)
    {
        var item = _modelBatches[$"{model}/{part}"].Items[index];
        return (item.Transform, item.Custom);
    }

    /// <summary>Replaces the collision shape (main thread); building the shape is the costliest step of a chunk update.</summary>
    /// <param name="points">Triangle points from <see cref="ChunkMeshUploader.Prepare"/>.</param>
    public void ApplyCollision(Vector3[] points)
    {
        ArgumentNullException.ThrowIfNull(points);
        var shape = ChunkMeshUploader.CreateCollisionShape(points);
        if (_body is null)
        {
            _body = new StaticBody3D { Name = "Body", CollisionLayer = CollisionLayers.ConstructsMask, CollisionMask = 0 };
            _shape = new CollisionShape3D { Name = "Shape" };
            _body.AddChild(_shape);
            AddChild(_body);
        }

        _shape!.Shape = shape;
    }

    /// <summary>Removes the render mesh.</summary>
    public void ClearMesh()
    {
        if (_meshInstance is null)
        {
            return;
        }

        RemoveChild(_meshInstance);
        _meshInstance.Free();
        _meshInstance = null;
    }

    /// <summary>Removes the collision body.</summary>
    public void ClearCollision()
    {
        if (_body is null)
        {
            return;
        }

        RemoveChild(_body);
        _body.Free();
        _body = null;
        _shape = null;
    }

    // Block-local right, up and back (the image of +X, +Y and +Z) in the construct, like the prefab shapes of ChunkMesher.
    private static Basis Orient(byte orientation) =>
        new(Axis(BlockOrientation.Right(orientation)), Axis(BlockOrientation.Up(orientation)), -Axis(BlockOrientation.Forward(orientation)));

    private static Vector3 Axis(Face face) => face switch
    {
        Face.PosX => new Vector3(1, 0, 0),
        Face.NegX => new Vector3(-1, 0, 0),
        Face.PosY => new Vector3(0, 1, 0),
        Face.NegY => new Vector3(0, -1, 0),
        Face.PosZ => new Vector3(0, 0, 1),
        _ => new Vector3(0, 0, -1),
    };

    private void AddModelPart(BlockModelLibrary library, string model, string part, Transform3D transform, Color custom)
    {
        var key = $"{model}/{part}";
        if (!_modelBatches.TryGetValue(key, out var batch))
        {
            if (!library.TryGetPart(model, part, out var mesh))
            {
                return;
            }

            var multiMesh = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, UseCustomData = true, Mesh = mesh };
            var node = new MultiMeshInstance3D { Name = $"Model_{model}_{part}", Multimesh = multiMesh };
            AddChild(node);
            batch = new ModelBatch(node, multiMesh);
            _modelBatches.Add(key, batch);
        }

        batch.Items.Add(new ModelItem(transform, custom));
    }

    private readonly record struct ModelItem(Transform3D Transform, Color Custom);

    // The instances of one mesh part in this chunk; the node and the item list live as long as the part is used.
    private sealed class ModelBatch(MultiMeshInstance3D node, MultiMesh multiMesh)
    {
        public MultiMeshInstance3D Node { get; } = node;

        public MultiMesh MultiMesh { get; } = multiMesh;

        public List<ModelItem> Items { get; } = [];
    }
}
