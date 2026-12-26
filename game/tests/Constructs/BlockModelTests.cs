using System.Diagnostics.CodeAnalysis;
using System.Text;

using GdUnit4;

using Godot;

using Horyzont.Constructs.Content;
using Horyzont.Core.Ids;
using Horyzont.Core.Operations;
using Horyzont.Core.World.Constructs;
using Horyzont.Game.Constructs;
using Horyzont.Game.Tests.Support;

using static GdUnit4.Assertions;

namespace Horyzont.Game.Tests.Constructs;

/// <summary>Block models in the real construct world, using ready meshes instead of imported assets.</summary>
[TestSuite]
public class BlockModelTests
{
    private const string Ghost = "core:ghost";
    private const string Door = "core:door";
    private const string Lamp = "core:lamp";

    [TestCase(Timeout = 120000)]
    [RequireGodotRuntime]
    public async Task ModelsOnly_TwoOrientations_ReuseBatch_AndFreeRemovedPartsAndChunks()
    {
        await using var scene = EngineTestScene.Create();
        var catalog = Catalog();
        using var w = new ConstructTestWorld(scene.Root, ConstructTestWorld.NewState(catalog), catalog: catalog, models: Library(catalog));
        var first = new CellPos(2, 3, 4);
        var second = new CellPos(5, 6, 7);
        var id = w.Create(first, Ghost);
        w.Set(id, second, Ghost, orientation: 9);
        await Settle(scene, w);

        var chunk = Chunk(w, id, first.Chunk);
        AssertThat(chunk.SurfaceCount).IsEqual(0);
        AssertThat(chunk.Body is null).IsTrue();
        AssertThat(chunk.IsEmpty).IsFalse();
        AssertThat(chunk.ModelInstanceCount).IsEqual(2);
        var batch = Batch(chunk, "ghost", "body");
        var multiMesh = batch.Multimesh;
        AssertThat(multiMesh.InstanceCount).IsEqual(2);
        AssertThat(multiMesh.TransformFormat).IsEqual(MultiMesh.TransformFormatEnum.Transform3D);
        AssertThat(multiMesh.UseCustomData).IsTrue();
        AssertThat(multiMesh.GetInstanceTransform(0)).IsEqual(new Transform3D(Basis.Identity, new Vector3(2.5, 3.5, 4.5)));
        AssertThat(multiMesh.GetInstanceTransform(1)).IsEqual(new Transform3D(
            new Basis(new Vector3(0, 0, -1), new Vector3(1, 0, 0), new Vector3(0, -1, 0)), new Vector3(5.5, 6.5, 7.5)));
        AssertThat(multiMesh.GetAabb().HasPoint(new Vector3(2.5, 3.5, 4.5))).IsTrue();
        AssertThat(multiMesh.GetAabb().HasPoint(new Vector3(5.5, 6.5, 7.5))).IsTrue();

        w.Set(id, first, Ghost, orientation: 1);
        await Settle(scene, w);
        AssertThat(ReferenceEquals(batch, Batch(chunk, "ghost", "body"))).IsTrue();
        AssertThat(ReferenceEquals(multiMesh, batch.Multimesh)).IsTrue();

        // Keep an ordinary mesh in the chunk while removing its last model part.
        w.Set(id, new CellPos(8, 8, 8));
        w.Clear(id, first);
        w.Clear(id, second);
        await Settle(scene, w);
        AssertThat(GodotObject.IsInstanceValid(batch)).IsFalse();
        AssertThat(chunk.ModelInstanceCount).IsEqual(0);
        AssertThat(chunk.GetChildren().OfType<MultiMeshInstance3D>().Count()).IsEqual(0);
        AssertThat(chunk.IsEmpty).IsFalse();

        var otherCell = new CellPos(18, 3, 4);
        w.Set(id, otherCell, Ghost);
        await Settle(scene, w);
        var otherChunk = Chunk(w, id, otherCell.Chunk);
        var otherBatch = Batch(otherChunk, "ghost", "body");
        w.Clear(id, otherCell);
        await Settle(scene, w);
        AssertThat(GodotObject.IsInstanceValid(otherBatch)).IsFalse();
        AssertThat(GodotObject.IsInstanceValid(otherChunk)).IsFalse();

        w.Set(id, first, Ghost);
        await Settle(scene, w);
        var finalBatch = Batch(chunk, "ghost", "body");
        w.Clear(id, first);
        w.Clear(id, new CellPos(8, 8, 8));
        await Settle(scene, w);
        AssertThat(w.World.TryGetConstruct(id, out _)).IsFalse();
        AssertThat(GodotObject.IsInstanceValid(finalBatch)).IsFalse();
        AssertThat(w.World.GetChildren().OfType<ConstructNode>().Count()).IsEqual(0);
    }

    [TestCase(Timeout = 120000)]
    [RequireGodotRuntime]
    public async Task LampToggle_UpdatesLinearCustomData_AndReusesBothBatches()
    {
        await using var scene = EngineTestScene.Create();
        var catalog = Catalog();
        using var w = new ConstructTestWorld(scene.Root, ConstructTestWorld.NewState(catalog), catalog: catalog, models: Library(catalog));
        var cell = new CellPos(3, 4, 5);
        var id = w.Create(cell, Lamp);
        await Settle(scene, w);
        var chunk = Chunk(w, id, cell.Chunk);
        var body = Batch(chunk, "lamp", "body");
        var glass = Batch(chunk, "lamp", "glass");
        AssertThat(chunk.ModelInstanceCount).IsEqual(2);
        var linear = Color.Color8(0xFF, 0xD9, 0xA0).SrgbToLinear();

        foreach (var state in new byte[] { 0, 1, 0 })
        {
            w.Apply(new BlockFunctionStateSetOp(id, cell, w.TypeId(Lamp), state));
            await Settle(scene, w);
            AssertThat(ReferenceEquals(body, Batch(chunk, "lamp", "body"))).IsTrue();
            AssertThat(ReferenceEquals(glass, Batch(chunk, "lamp", "glass"))).IsTrue();
            var custom = glass.Multimesh.GetInstanceCustomData(0);
            AssertThat(Math.Abs(custom.R - linear.R) < 0.001f).IsTrue();
            AssertThat(Math.Abs(custom.G - linear.G) < 0.001f).IsTrue();
            AssertThat(Math.Abs(custom.B - linear.B) < 0.001f).IsTrue();
            AssertThat(custom.A).IsEqual((float)state);
            AssertThat(chunk.Lamps.Count).IsEqual((int)state);
        }
    }

    [TestCase(Timeout = 120000)]
    [RequireGodotRuntime]
    public async Task DoorToggle_OnChunkBorder_RebuildsNeighbourParts_AndKeepsOpenModelsOnlyChunks()
    {
        await using var scene = EngineTestScene.Create();
        var catalog = Catalog();
        using var w = new ConstructTestWorld(scene.Root, ConstructTestWorld.NewState(catalog), catalog: catalog, models: Library(catalog));
        var bottom = new CellPos(3, 15, 3);
        var top = new CellPos(3, 16, 3);
        var id = w.Create(bottom, Door);
        w.Set(id, top, Door);
        await Settle(scene, w);
        var lowerChunk = Chunk(w, id, bottom.Chunk);
        var upperChunk = Chunk(w, id, top.Chunk);
        var oldBottom = Batch(lowerChunk, "door", "closed_bottom");
        var oldTop = Batch(upperChunk, "door", "closed_top");

        w.Apply(new BlockFunctionStateSetOp(id, top, w.TypeId(Door), 1));
        await Settle(scene, w);
        AssertThat(Batch(lowerChunk, "door", "closed_single").Multimesh.InstanceCount).IsEqual(1);
        AssertThat(Batch(upperChunk, "door", "open_single").Multimesh.InstanceCount).IsEqual(1);
        AssertThat(GodotObject.IsInstanceValid(oldBottom)).IsFalse();
        AssertThat(GodotObject.IsInstanceValid(oldTop)).IsFalse();
        AssertThat(upperChunk.Body is null).IsTrue();
        AssertThat(upperChunk.MeshInstance is null).IsTrue();
        AssertThat(upperChunk.IsEmpty).IsFalse();

        w.Apply(new BlockFunctionStateSetOp(id, bottom, w.TypeId(Door), 1));
        await Settle(scene, w);
        AssertThat(Batch(lowerChunk, "door", "open_bottom").Multimesh.InstanceCount).IsEqual(1);
        AssertThat(Batch(upperChunk, "door", "open_top").Multimesh.InstanceCount).IsEqual(1);
        AssertThat(lowerChunk.Body is null).IsTrue();
    }

    [TestCase(Timeout = 120000)]
    [RequireGodotRuntime]
    public async Task CollisionOnly_ModelledDoor_HasCollisionAndNoMultiMeshes()
    {
        await using var scene = EngineTestScene.Create();
        var catalog = Catalog();
        var options = new ConstructWorldOptions { Mode = ConstructWorldMode.CollisionOnly, LoadAllWithoutViewers = true };
        using var w = new ConstructTestWorld(scene.Root, ConstructTestWorld.NewState(catalog), options, catalog: catalog);
        var id = w.Create(new CellPos(2, 3, 4), Door);
        await Settle(scene, w);
        var chunk = Chunk(w, id, new ChunkPos(0, 0, 0));
        AssertThat(chunk.CollisionTriangleCount).IsEqual(12);
        AssertThat(chunk.ModelInstanceCount).IsEqual(0);
        AssertThat(chunk.GetChildren().OfType<MultiMeshInstance3D>().Count()).IsEqual(0);
    }

    [TestCase]
    [RequireGodotRuntime]
    public void BlockMeshFactory_ModelledBlock_ReturnsNull()
    {
        var catalog = Catalog();
        var state = ConstructTestWorld.NewState(catalog);
        var table = Horyzont.Constructs.Meshing.BlockRenderTable.Build(state.BlockTypes.Entries, catalog);
        state.BlockTypes.TryGetId(Ghost, out var type);
        AssertThat(new BlockMeshFactory(table).CreateBlockMesh(type, 0) is null).IsTrue();
    }

    [TestCase]
    [RequireGodotRuntime]
    public void Library_MissingFile_ReportsItsPath()
    {
        AssertThrown(() => BlockModelLibrary.Load(Catalog())).IsInstanceOf<InvalidDataException>()
            .HasMessage("Block model 'res://assets/blocks/ghost.glb' is missing.");
    }

    [TestCase]
    [RequireGodotRuntime]
    public void Library_ReadyMeshes_UsesGlassShaderAndKeepsImportedBodyMaterialWithoutTextures()
    {
        var bodyMaterial = new StandardMaterial3D { ResourceName = "metal" };
        var glassMaterial = new StandardMaterial3D { ResourceName = "glass" };
        var body = new BoxMesh { Material = bodyMaterial };
        var glass = new BoxMesh { Material = glassMaterial };
        using var library = BlockModelLibrary.FromMeshes(new Dictionary<string, Dictionary<string, Mesh>>(StringComparer.Ordinal)
        {
            ["lamp"] = new(StringComparer.Ordinal) { ["body"] = body, ["glass"] = glass },
        });
        AssertThat(library.TryGetPart("lamp", "glass", out var part)).IsTrue();
        AssertThat(part!.SurfaceGetMaterial(0) is ShaderMaterial).IsTrue();
        AssertThat(((ShaderMaterial)part.SurfaceGetMaterial(0)).Shader.ResourcePath).IsEqual("res://shaders/block_glass.gdshader");
        AssertThat(library.TryGetPart("lamp", "body", out part)).IsTrue();
        AssertThat(ReferenceEquals(part!.SurfaceGetMaterial(0), bodyMaterial)).IsTrue();
        AssertThat(library.TryGetPart("lamp", "missing", out _)).IsFalse();
    }

    private static BlockTypeCatalog Catalog() => BlockTypeCatalog.Parse(Encoding.UTF8.GetBytes("""
        {
          "formatVersion": 2,
          "materials": [ { "key": "stone", "color": "#808080" } ],
          "blocks": [
            { "key": "core:ghost", "shape": "cube", "mass": 100, "material": "stone", "collision": false, "model": "ghost" },
            { "key": "core:stone_block", "shape": "cube", "mass": 100, "material": "stone" },
            { "key": "core:door", "shape": "cube", "mass": 100, "material": "stone", "function": { "kind": "door" }, "model": "door" },
            { "key": "core:lamp", "shape": "cube", "mass": 20, "material": "stone", "model": "lamp",
              "function": { "kind": "light", "range": 8, "color": "#FFD9A0", "energy": 1.5 } }
          ]
        }
        """), new NoMeshes());

    private static BlockModelLibrary Library(BlockTypeCatalog catalog)
    {
        var models = new Dictionary<string, Dictionary<string, Mesh>>(StringComparer.Ordinal);
        foreach (var block in catalog.Blocks)
        {
            if (block.Model is not { } model)
            {
                continue;
            }

            var parts = new Dictionary<string, Mesh>(StringComparer.Ordinal);
            foreach (var part in BlockModelLibrary.PartNames(block.Def.Function.Kind))
            {
                parts.Add(part, new BoxMesh());
            }

            models.Add(model, parts);
        }

        return BlockModelLibrary.FromMeshes(models);
    }

    private static async Task Settle(EngineTestScene scene, ConstructTestWorld w) =>
        AssertThat(await scene.WaitFramesUntil(() => w.World.PendingJobs == 0, 600)).IsTrue();

    private static ConstructChunkNode Chunk(ConstructTestWorld w, EntityId id, ChunkPos position)
    {
        AssertThat(w.World.TryGetConstruct(id, out var construct)).IsTrue();
        AssertThat(construct!.TryGetChunk(position, out var chunk)).IsTrue();
        return chunk!;
    }

    private static MultiMeshInstance3D Batch(ConstructChunkNode chunk, string model, string part) =>
        chunk.GetNode<MultiMeshInstance3D>($"Model_{model}_{part}");

    private sealed class NoMeshes : IShapeMeshResolver
    {
        public bool TryResolve(string meshRef, [NotNullWhen(true)] out ShapeMesh? mesh)
        {
            mesh = null;
            return false;
        }
    }
}
