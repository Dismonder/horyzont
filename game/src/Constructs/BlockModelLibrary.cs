using System.Diagnostics.CodeAnalysis;

using Godot;

using Horyzont.Constructs.Content;
using Horyzont.Constructs.Meshing;
using Horyzont.Core.World.Blocks;

namespace Horyzont.Game.Constructs;

/// <summary>
/// The meshes of the block models (W2-M1): for every model of the content, the mesh of each part, with the materials set on the mesh
/// surfaces. Created on the main thread at start; invalid content (a missing file or part) stops the start, like <see cref="BlockContentLoader"/>.
/// </summary>
public sealed class BlockModelLibrary : IDisposable
{
    /// <summary>Name of the mesh part of every block that is not a door and not a lamp; also the metal frame of a lamp.</summary>
    public const string BodyPart = "body";

    /// <summary>Name of the glass of a lamp: the part that shines.</summary>
    public const string GlassPart = "glass";

    private const string ModelFolder = "res://assets/blocks/";
    private const string GlassShaderPath = "res://shaders/block_glass.gdshader";
    private const string AlbedoPath = ModelFolder + "blocks_albedo.png";
    private const string NormalPath = ModelFolder + "blocks_normal.png";
    private const string OrmPath = ModelFolder + "blocks_orm.png";

    // Order of BlockModelPart within each state: single, bottom, middle, top.
    private static readonly string[] _doorParts =
    [
        "closed_single", "closed_bottom", "closed_middle", "closed_top", "open_single", "open_bottom", "open_middle", "open_top",
    ];

    private static readonly string[] _lampParts = [BodyPart, GlassPart];

    private static readonly string[] _bodyParts = [BodyPart];

    private readonly Dictionary<string, Dictionary<string, Mesh>> _models;
    private readonly OrmMaterial3D? _shared;
    private ShaderMaterial? _glass;

    private BlockModelLibrary(Dictionary<string, Dictionary<string, Mesh>> models)
    {
        _models = models;
        _shared = models.Count == 0 ? null : CreateShared();
        foreach (var parts in models.Values)
        {
            foreach (var mesh in parts.Values)
            {
                SetMaterials(mesh);
            }
        }
    }

    /// <summary>Loads every model the content names from <c>res://assets/blocks/NAME.glb</c>.</summary>
    /// <param name="catalog">Block content.</param>
    /// <returns>The library; empty when no block has a model.</returns>
    /// <exception cref="InvalidDataException">A model file or one of its parts is missing.</exception>
    public static BlockModelLibrary Load(BlockTypeCatalog catalog)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        var needed = new Dictionary<string, HashSet<string>>(StringComparer.Ordinal);
        foreach (var block in catalog.Blocks)
        {
            if (block.Model is not { } model)
            {
                continue;
            }

            if (!needed.TryGetValue(model, out var parts))
            {
                parts = new HashSet<string>(StringComparer.Ordinal);
                needed.Add(model, parts);
            }

            parts.UnionWith(PartNames(block.Def.Function.Kind));
        }

        var models = new Dictionary<string, Dictionary<string, Mesh>>(StringComparer.Ordinal);
        foreach (var (model, parts) in needed)
        {
            models.Add(model, LoadModel(model, parts));
        }

        return new BlockModelLibrary(models);
    }

    /// <summary>Names of the mesh parts a model needs for a block of this function.</summary>
    /// <param name="kind">Function of the block.</param>
    /// <returns>The part names.</returns>
    public static IReadOnlyList<string> PartNames(BlockFunctionKind kind) => kind switch
    {
        BlockFunctionKind.Door => _doorParts,
        BlockFunctionKind.Light => _lampParts,
        _ => _bodyParts,
    };

    /// <summary>Name of the mesh part of a door.</summary>
    /// <param name="open">Whether the door is open (function state other than 0).</param>
    /// <param name="part">Variant from the mesher.</param>
    /// <returns>The part name, for example <c>closed_top</c>.</returns>
    public static string DoorPartName(bool open, BlockModelPart part) => _doorParts[(open ? 4 : 0) + (int)part];

    /// <summary>Finds the mesh of a part.</summary>
    /// <param name="model">Model name from the content.</param>
    /// <param name="part">Part name.</param>
    /// <param name="mesh">The mesh when present.</param>
    /// <returns>True when the library has the part.</returns>
    public bool TryGetPart(string model, string part, [NotNullWhen(true)] out Mesh? mesh)
    {
        mesh = null;
        return _models.TryGetValue(model, out var parts) && parts.TryGetValue(part, out mesh);
    }

    /// <inheritdoc />
    public void Dispose()
    {
        foreach (var parts in _models.Values)
        {
            foreach (var mesh in parts.Values)
            {
                mesh.Dispose();
            }
        }

        _glass?.Dispose();
        _shared?.Dispose();
    }

    /// <summary>Creates a library from ready meshes (model name, then part name), so that engine tests need no asset file. It owns the meshes.</summary>
    internal static BlockModelLibrary FromMeshes(Dictionary<string, Dictionary<string, Mesh>> models)
    {
        ArgumentNullException.ThrowIfNull(models);
        return new BlockModelLibrary(models);
    }

    private static Dictionary<string, Mesh> LoadModel(string model, HashSet<string> parts)
    {
        var path = $"{ModelFolder}{model}.glb";
        if (!ResourceLoader.Exists(path))
        {
            throw new InvalidDataException($"Block model '{path}' is missing.");
        }

        using var scene = ResourceLoader.Load<PackedScene>(path) ?? throw new InvalidDataException($"Block model '{path}' cannot be loaded.");
        var root = scene.Instantiate();
        try
        {
            var meshes = new Dictionary<string, Mesh>(StringComparer.Ordinal);
            foreach (var part in parts)
            {
                var node = root.GetNodeOrNull<MeshInstance3D>(part) ?? throw new InvalidDataException($"Block model '{path}' has no mesh part '{part}'.");
                meshes.Add(part, node.Mesh ?? throw new InvalidDataException($"Block model '{path}': part '{part}' has no mesh."));
            }

            return meshes;
        }
        finally
        {
            root.Free();
        }
    }

    // A surface with the material 'glass' gets the glass shader, every other one the shared ORM material (when its textures exist);
    // without them the material imported with the mesh stays.
    private void SetMaterials(Mesh mesh)
    {
        for (var surface = 0; surface < mesh.GetSurfaceCount(); surface++)
        {
            if (mesh.SurfaceGetMaterial(surface)?.ResourceName == "glass")
            {
                mesh.SurfaceSetMaterial(surface, _glass ??= CreateGlass());
            }
            else if (_shared is not null)
            {
                mesh.SurfaceSetMaterial(surface, _shared);
            }
        }
    }

    private static ShaderMaterial CreateGlass()
    {
        var shader = ResourceLoader.Load<Shader>(GlassShaderPath) ?? throw new InvalidDataException($"Shader '{GlassShaderPath}' is missing.");
        return new ShaderMaterial { Shader = shader, ResourceName = "glass" };
    }

    private static OrmMaterial3D? CreateShared()
    {
        if (!ResourceLoader.Exists(AlbedoPath) || !ResourceLoader.Exists(NormalPath) || !ResourceLoader.Exists(OrmPath))
        {
            return null;
        }

        return new OrmMaterial3D
        {
            AlbedoTexture = ResourceLoader.Load<Texture2D>(AlbedoPath),
            NormalEnabled = true,
            NormalTexture = ResourceLoader.Load<Texture2D>(NormalPath),
            OrmTexture = ResourceLoader.Load<Texture2D>(OrmPath),
        };
    }
}
